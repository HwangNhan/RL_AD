"""The one allowlist of SHA-256 values the grounded-v2 release is held to. This module only reads files.

Where each value comes from (tests/test_grounded_release_integrity.py re-checks this against the two records):
  EXPECTED_CONFIG                    outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json
  EXPECTED_EVIDENCE_MANIFEST_SHA256  outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json, key evidence_manifest
  EXPECTED_FIGURES                   outputs/review3/final_submission_v1/RELEASE_CANDIDATE_MANIFEST.json, key figures

A mismatch is an error to report. These values are never recomputed from the files they check: changing one is a deliberate,
reviewed edit of this source file. The manifest's own hash is pinned because a manifest rewritten to agree with a changed file
would otherwise pass.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from rladpath.paths import CODE_ROOT

CODE = 'GROUNDED_CONFIG_INTEGRITY_MISMATCH'
EVIDENCE_MANIFEST_REL = 'outputs/review3/rl_final_integration_v1/FINAL_EVIDENCE_MANIFEST.json'
EXPECTED_EVIDENCE_MANIFEST_SHA256 = 'f3e08185718cd5cc8fd273bb0f8a03243852fa461406b8ad3bfb8b0f39ba9c0d'
EXPECTED_CONFIG = {
    'outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml': '578ceb28db2994e03c16aab3ed55bc52ec35fd3ab9da1bf9657cb6c77fa04b7a',
    'configs/grounded_v2_c5_freeze.yaml': 'e499e2b525221b64d4374c99c19793fa8ed195f07aa28b7fefd2667b0496a0af',
    'configs/reward_profile_rigaki_goel_v1.yaml': '2f12852b7e67d85270b4381e054a3db96cb18a9f2805e8febb646c3b6d5c8e85',
}
_FIGURES_DIR = 'outputs/review3/rl_final_integration_v1/figures/'
EXPECTED_FIGURES = {_FIGURES_DIR + name: value for name, value in {
    'fig_alternative_coverage.png': 'fd925a730f89da7d6bfc01f29e740e689125e5276240546b16fde750eb35994c',
    'fig_alternative_coverage.svg': 'f368786b38db5b24c00fae0811fde732b2272512d3875d5c6a8b7c592466e2ab',
    'fig_choke_delta.png': '345efd70ab3a8c3bbf7fe01f1149284a1351990ac3ad574c72636696ae329736',
    'fig_choke_delta.svg': 'cd9699ed3dbfd0adb943df75ffe36179c755ef030dc1299971a80f2e470c6745',
    'fig_expected_actions.png': '946c399754135ba4e3a2ece21d062451966d74fa02b25afec8ab2398ba56bc29',
    'fig_expected_actions.svg': '62d3765ceff0cd4cb5675dfe0f543f2415cc18e5a7a012664497646bd4e22b93',
    'fig_expected_return.png': '3e4b1480ff66696266908b07fbedc9fff28e2d2b22e42e5f7e6acf7cdd9f0117',
    'fig_expected_return.svg': '29964ca4cba89ff3986b7bb78229c08fae1b336bb3274d825486309eceef8fea',
    'fig_goal_detection.png': '676442d7e88f8084d585319be321301e61fc0cd5b87f4fcc6472cec2126c316f',
    'fig_goal_detection.svg': 'b8a8bda240c4ac69e4f92a31ac963f73553dbb7f1d6a2fe608c9a534551a9778',
    'fig_latency.png': 'c98867bc1e56b325b462b0e02b3188e068f4b5b68353adcb6ce7e7cc134ad281',
    'fig_latency.svg': '9050381c0215942d3c8d48c2541c1911d6e81598f03dae91bc59cc389c449fc0',
    'fig_q_convergence.png': '8f1713d1f37f5096c52669fc7b3642b00b4513322747daf835d76df20b926d06',
    'fig_q_convergence.svg': 'e42a849f069834e84d24856844c867fc11815b0a8e845295d3945dbd93d2639d',
    'fig_serving_ram.png': 'e67d8c8b70c6632209a3b03e6e23bea5e7f15613853966ed86cd72342697eb4f',
    'fig_serving_ram.svg': '16fd0cba676eb71054ca13e85b4b13c77e5fda0a2e20dbf8f1a05f3845db890d',
    'fig_win_loss_matrix.png': 'ac1b17c493849a3deb8b1537fd2b485f04c78e880ac0ac5e3fabb03bbfb27537',
    'fig_win_loss_matrix.svg': '176ce92e0535b5fa3048c77b20334e58d465f9ee804bf2b019d781ddc3de9099',
}.items()}


class ReleaseIntegrityError(Exception):
    """A frozen configuration file differs from its locked hash. `mismatches` holds repository-relative paths only."""

    def __init__(self, mismatches):
        self.code, self.status, self.mismatches = CODE, 409, list(mismatches)
        self.message = 'Cấu hình grounded-v2 đã khóa không khớp SHA-256: ' + '; '.join(
            f"{m['file']} (expected {m['expected']}, actual {m['actual'] or 'không đọc được'})" for m in self.mismatches)
        super().__init__(self.message)


def file_sha256(path):
    """The file's SHA-256, or None when it cannot be read: a missing file is a mismatch, not a crash."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def mismatches(root, expected):
    """One record per file of `expected` {relative path: sha256} whose bytes under `root` differ."""
    found = []
    for rel, value in expected.items():
        actual = file_sha256(Path(root) / rel)
        if actual != value:
            found.append({'file': rel, 'expected': value, 'actual': actual})
    return found


def config_mismatches(root=CODE_ROOT):
    return mismatches(root, EXPECTED_CONFIG)


def verify_config(root=CODE_ROOT):
    found = config_mismatches(root)
    if found:
        raise ReleaseIntegrityError(found)
