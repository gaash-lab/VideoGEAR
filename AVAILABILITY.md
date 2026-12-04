# Media availability (2026-11-14)

Our own run of `get_videogear.py` over the 1374 benchmark files (1374 tried), from a copy of this package. Exact: byte-identical to the benchmark file; verified: same content (fingerprint rule in README.md); failed: not rebuilt.

| Result | Source videos | Reference images | All |
|---|---|---|---|
| exact | 279 | 658 | 937 |
| verified | 261 | 175 | 436 |
| approximate | 0 | 1 | 1 |
| failed | 0 | 0 | 0 |

Source videos by the computer that made the benchmark file (x264 threads stored in the file):

| Encoder threads | Exact | Verified | Failed | Lowest verified (worst / mean, dB) |
|---|---|---|---|---|
| 12 | 0 | 261 | 0 | 48.3 / 52.9 |
| 22 | 279 | 0 | 0 | - |

Provider originals against the recorded SHA-256: 595 match, 3 changed at the provider, 775 with no recorded hash (compared through the built file).
Lowest verified scores (worst frame / mean, dB): 48.3 / 52.9; 49.4 / 56.6; 50.8 / 50.8; 50.8 / 55.2; 51.0 / 54.8.
A second encode of every source video with one encoder thread scored at least 49.9 dB on its worst frame (534 videos tried).

Approximate (a hand edit that the recipe approximates):

- `data/batches/batch_024/input/SRVG/SRVG-Inverse-24/cream_domino_tile_standing_on_its_long_edge/image.jpg`: 46.1 dB; a hand edit of the linked photo: the right tile cropped and the edge of the left tile painted over with background; the same tile (pips and texture match); this recipe approximates the edit (46.1 dB)
