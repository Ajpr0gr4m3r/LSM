"""Acumulación de observaciones aceptadas, sin bajar umbrales del modelo."""

def update_stability(session, label_id, accepted, rejection_code, tolerated_misses=1):
    if not accepted:
        session.stable_misses += 1
        ambiguous_rival = session.stable_label != label_id and rejection_code == 'confidence'
        if (session.stable_misses >= tolerated_misses + 1
                or (session.stable_label != label_id and not ambiguous_rival)):
            session.stable_label, session.stable_count, session.stable_misses = None, 0, 0
    elif session.stable_label == label_id:
        session.stable_count += 1
        session.stable_misses = 0
    else:
        session.stable_label, session.stable_count, session.stable_misses = label_id, 1, 0
    # Un rival rechazado no recibe las confirmaciones acumuladas de otra seña.
    return session.stable_count if session.stable_label == label_id else 0
