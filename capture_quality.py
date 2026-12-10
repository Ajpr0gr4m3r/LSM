"""Controles geométricos compartidos. No dibuja ni guarda imágenes."""
import numpy as np
from recognition_features import regions


# Distancia y encuadre a partir del cuerpo: MediaPipe estima muñecas y nariz aunque
# queden fuera de la imagen, así se puede decir hacia dónde moverse.
TOO_CLOSE = .62      # hombros más anchos que esta fracción de la imagen
TOO_FAR = .10        # hombros más angostos que esto


def framing_hint(pose, left, right):
    if not np.all(pose[[11, 12], 3] >= .4):
        if np.all(pose[[11, 12], :2] != 0) and np.all(pose[[11, 12], 1] > .97):
            # Hombros por abajo de la imagen (persona muy abajo o muy cerca): sin ellos el
            # modelo pierde la referencia del cuerpo y confunde letras (simulación de personas).
            return 'Tus hombros quedan fuera de la imagen, por abajo: aléjate un paso o inclina la cámara un poco hacia abajo.'
        return None
    width = float(abs(pose[11, 0] - pose[12, 0]))
    for wrist, hand in ((15, left), (16, right)):
        x, y = pose[wrist, :2]
        if not np.any(hand != 0) and np.any(pose[wrist, :2] != 0) and (y > 1 or x < 0 or x > 1):
            # Puede ser reposo entre señas o que la persona está muy cerca: se dicen las dos cosas.
            return ('Sube las manos a la altura del pecho; si al señar se salen por abajo de la imagen, aléjate un paso.'
                    if y > 1 else 'Tus manos salen por un lado de la imagen: colócate al centro.')
    if np.any(pose[0, :2] != 0) and pose[0, 1] < 0:
        return 'Tu cara sale de la imagen: aléjate un poco o sube la cámara.'
    if width > TOO_CLOSE:
        return 'Estás muy cerca de la cámara: aléjate un paso para que quepan tus manos y tu cara.'
    if 0 < width < TOO_FAR:
        return 'Estás lejos de la cámara: acércate un paso.'
    return None


# Comprueba manos completas, tamaño de palma, límites del encuadre y visibilidad del torso.
def landmark_quality(points):
    pose, _, left, right = regions(np.asarray(points, dtype=np.float32))
    hands = [h for h in (left, right) if np.any(h != 0)]
    issues = []
    if not hands:
        issues.append('Coloca al menos una mano dentro del encuadre.')
    complete = 0
    for hand in hands:
        finite = np.isfinite(hand).all()
        inside = np.mean(np.all((hand[:, :2] >= .015) & (hand[:, :2] <= .985), axis=1))
        palm = np.linalg.norm(hand[9] - hand[0])
        distinct = len(np.unique(np.round(hand, 5), axis=0))
        if not finite or inside < .95 or np.any(hand[:, :2] < 0) or np.any(hand[:, :2] > 1):
            issues.append('Aleja la mano del borde: hay dedos fuera de cuadro.')
        elif palm < .008 or distinct < 15:
            issues.append('Acerca un poco la mano y muestra los dedos completos.')
        else:
            complete += 1
    torso = bool(np.all(pose[[11,12],3] >= .4))
    hint = framing_hint(pose, left, right)
    if not torso:
        # Sin hombros, framing_hint solo dice algo si se sabe por qué (quedan abajo).
        issues.append(hint or 'Incluye los hombros en el encuadre para estabilizar la posición.')
        hint = None
    if hint:
        # Sin manos, decir POR QUÉ no se ven ayuda más que «coloca una mano».
        issues.insert(0 if not hands else len(issues), hint)
    usable = bool(complete and complete == len(hands))
    return {'usable': usable, 'hands': len(hands), 'torso': torso,
            'score': round((1.0 if usable else .2 if hands else 0) * (1 if torso else .85), 2),
            'message': issues[0] if issues else 'Buen encuadre. Haz la seña completa.', 'issues': list(dict.fromkeys(issues))}


# Mide brillo y variación del Laplaciano para advertir oscuridad, exceso de luz o poco enfoque.
def image_quality(image):
    import cv2
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    brightness = float(gray.mean())
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    messages = []
    if brightness < 35:
        messages.append('Falta luz. Ilumina las manos de frente.')
    elif brightness > 235:
        messages.append('Hay demasiada luz. Evita el contraluz o la sobreexposición.')
    if sharpness < 8:
        messages.append('La imagen está poco definida. Revisa el enfoque y limpia la cámara.')
    return {'brightness': round(brightness,1), 'sharpness': round(sharpness,1), 'warnings': messages}


# Resume la proporción de detecciones utilizables y advierte movimiento al final de una toma.
def sequence_quality(points):
    reports = [landmark_quality(frame) for frame in points]
    ratio = float(np.mean([r['usable'] for r in reports]))
    hands = regions(np.asarray(points))[-2:]
    trajectory = np.concatenate([hand[:,0,:2] for hand in hands], axis=1)
    motion = np.linalg.norm(np.diff(trajectory, axis=0), axis=1)
    end_motion = float(np.mean(motion[-4:])) if len(motion) else 0
    return {'boundary_warning': end_motion > .03, 'end_motion': round(end_motion,4), 'usable_ratio': round(ratio,3), 'low_quality': ratio < .8,
            'message': 'Repite la toma con las manos completas y dentro del encuadre.' if ratio < .8 else 'Encuadre válido.'}


# Evalúa luz y enfoque dentro de las regiones de manos, usando las mismas coordenadas que el detector.
def hand_image_quality(image, points):
    """Inspect actual hand regions in the SAME mirrored coordinate frame.

    A dark/textureless wall should not veto a well-lit, focused hand. Keep the
    original image-quality thresholds and inspect each visible hand separately.
    """
    pose, face, left, right = regions(np.asarray(points, np.float32))
    height, width = image.shape[:2]
    reports = []
    for hand in (left, right):
        if not np.any(hand) or not np.isfinite(hand).all():
            continue
        low = hand[:, :2].min(axis=0); high = hand[:, :2].max(axis=0)
        pad = np.maximum((high-low)*.2, .01)
        x0,y0 = np.floor(np.maximum(low-pad,0)*[width,height]).astype(int)
        x1,y1 = np.ceil(np.minimum(high+pad,1)*[width,height]).astype(int)
        if x1-x0 >= 12 and y1-y0 >= 12:
            reports.append(image_quality(image[y0:y1,x0:x1]))
    if not reports:
        return {**image_quality(image), 'scope':'frame'}
    warnings = list(dict.fromkeys(message for report in reports for message in report['warnings']))
    return {'scope':'hands','brightness':min(report['brightness'] for report in reports),
            'sharpness':min(report['sharpness'] for report in reports),'warnings':warnings,
            'hands_evaluated':len(reports)}


def consistent_palm(reference, candidate):
    """Compare two detections of the same frame, allowing finger articulation.

    Wrist-only matching can accept an inverted or collapsed palm from the ROI
    detector. Compare MCPs in image pixels; do not normalize away orientation.
    This is not a temporal motion filter and does not restrict moving signs.
    """
    a, b = np.asarray(reference, float), np.asarray(candidate, float)
    if a.shape != (21, 2) or b.shape != (21, 2):
        return False
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        return False
    axis_a, axis_b = a[9]-a[0], b[9]-b[0]
    scale_a, scale_b = np.linalg.norm(axis_a), np.linalg.norm(axis_b)
    if min(scale_a, scale_b) < 1e-6:
        return False
    if not .5 <= scale_b/scale_a <= 2.0 or np.dot(axis_a, axis_b) <= 0:
        return False
    palm = [5, 9, 13, 17]
    error = np.linalg.norm((a[palm]-a[0])-(b[palm]-b[0]), axis=1)
    return bool(np.median(error) <= .65 * max(scale_a, scale_b))


def stable_hand_crop(xy, proposed, previous, image_size, now):
    """Keep video-tracker coordinates fixed until fingers approach the ROI edge.

    The crop is only a search region, never a replacement for a fresh detection.
    Reframe when the hand grows, becomes too small, or the frame size changes.
    """
    width, height = image_size
    if previous is not None and now-previous[3] <= .35 and previous[4:] == (width, height):
        x, y, size = previous[:3]
        low, high = np.min(xy, axis=0), np.max(xy, axis=0)
        margin = .10*size
        span = float(np.max(high-low))
        if (np.all(low >= [x+margin, y+margin])
                and np.all(high <= [x+size-margin, y+size-margin])
                and span >= .25*size):
            return (x, y, size, now, width, height)
    return (*proposed, now, width, height)
