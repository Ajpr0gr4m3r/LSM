'use strict';
// La detección en el dispositivo debe producir EXACTAMENTE el mismo vector que el
// servidor (utils.extract_keypoints): mismo orden, mismos puntos de la cara y
// ceros cuando falta una región. Si no, el modelo vería datos distintos.
const assert = require('node:assert/strict');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { test } = require('node:test');
const { senaKeypoints, SENA_FACE_KEY_INDICES } = require('../static/local_tracking.js');

const landmarks = (n, base) => Array.from({ length: n }, (_, i) => ({
  x: base + i * .001, y: base + i * .002, z: -i * .0005, visibility: .9 - i * .001 }));

function serverVector() {
  const code = `
import sys, json, types
import utils
def lms(n, base):
    return types.SimpleNamespace(landmark=[types.SimpleNamespace(x=base+i*.001, y=base+i*.002, z=-i*.0005, visibility=.9-i*.001) for i in range(n)])
r = types.SimpleNamespace(pose_landmarks=lms(33,.1), face_landmarks=lms(468,.3), left_hand_landmarks=None, right_hand_landmarks=lms(21,.6))
print(json.dumps([round(float(v),5) for v in utils.extract_keypoints(r)]))`;
  for (const python of [process.env.PYTHON, 'python3', 'python'].filter(Boolean)) {
    try {
      const out = execFileSync(python, ['-c', code], { cwd: path.join(__dirname, '..'), encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'ignore'], env: { ...process.env, TF_CPP_MIN_LOG_LEVEL: '3' } });
      return JSON.parse(out.trim().split('\n').pop());
    } catch (_) {}
  }
  return null;
}

test('mismo vector de 492 valores que el servidor', (t) => {
  const reference = serverVector();
  if (!reference) return t.skip('Python con mediapipe no disponible');
  const local = senaKeypoints({ poseLandmarks: landmarks(33, .1), faceLandmarks: landmarks(468, .3),
    leftHandLandmarks: undefined, rightHandLandmarks: landmarks(21, .6) });
  assert.equal(local.length, 492);
  for (let i = 0; i < 492; i++) assert.ok(Math.abs(local[i] - reference[i]) < 2e-5, `índice ${i}: ${local[i]} ≠ ${reference[i]}`);
});

test('regiones ausentes quedan en cero y la cara usa 78 puntos', () => {
  assert.equal(SENA_FACE_KEY_INDICES.length, 78);
  const v = senaKeypoints({ poseLandmarks: null, faceLandmarks: null, leftHandLandmarks: null, rightHandLandmarks: null });
  assert.equal(v.length, 492);
  assert.ok(v.every(x => x === 0));
});

test('Poca luz en el navegador: se aclara solo una imagen oscura, igual que en el servidor', () => {
  const { senaLightFilterFor } = require('../static/local_tracking.js');
  assert.equal(senaLightFilterFor(120), 'none');
  assert.equal(senaLightFilterFor(240), 'none');   // oscurecer no recupera manos: no se toca
  assert.equal(senaLightFilterFor(60), 'brightness(2.00)');
  assert.equal(senaLightFilterFor(10), 'brightness(3.00)');
  assert.equal(senaLightFilterFor(NaN), 'none');
});
