# IAA v1 - Team 188

Frames per clip: 20; IoU >= 0.5; lane buffer radius 5.0 px.
Pairwise agreement, not accuracy against ground truth. A is precision denominator, B recall denominator.

| Class | A count | B count | Matches | Micro F1 |
|---|---:|---:|---:|---:|
| lane | 205 | 235 | 114 | 0.5182 |
| drivable | 204 | 200 | 120 | 0.5941 |
| traffic_light | 160 | 160 | 57 | 0.3563 |
| traffic_sign | 360 | 446 | 295 | 0.7320 |
| crosswalk | 46 | 46 | 0 | 0.0000 |

## Pairwise results
| Clip | A | B | Class | Precision | Recall | F1 | Mean IoU | Lane px | ID switch candidates A/B |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| c08 | mai | manh | lane | 0.5500 | 0.2750 | 0.3667 | 0.6624 | 2.4363 | 0.0000/0.0000 |
| c08 | mai | manh | drivable | 0.0000 | 0.0000 | 0.0000 | N/A | N/A | N/A/N/A |
| c08 | mai | manh | traffic_light | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c08 | mai | manh | traffic_sign | 0.9333 | 0.7071 | 0.8046 | 0.7154 | N/A | 0.0000/0.0000 |
| c08 | mai | manh | crosswalk | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c08 | mai | thuong | lane | 0.2500 | 0.1429 | 0.1818 | 0.5670 | 5.6728 | 0.0000/0.0000 |
| c08 | mai | thuong | drivable | 0.6667 | 0.6667 | 0.6667 | 0.7694 | N/A | 0.0000/0.0000 |
| c08 | mai | thuong | traffic_light | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c08 | mai | thuong | traffic_sign | 0.9333 | 0.6542 | 0.7692 | 0.7165 | N/A | 4.0000/0.0000 |
| c08 | mai | thuong | crosswalk | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c08 | manh | thuong | lane | 0.1750 | 0.2000 | 0.1867 | 0.6760 | 3.6441 | 0.0000/0.0000 |
| c08 | manh | thuong | drivable | 1.0000 | 0.3333 | 0.5000 | 0.5849 | N/A | 0.0000/0.0000 |
| c08 | manh | thuong | traffic_light | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c08 | manh | thuong | traffic_sign | 0.8485 | 0.7850 | 0.8155 | 0.6454 | N/A | 0.0000/0.0000 |
| c08 | manh | thuong | crosswalk | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c10 | mai | manh | lane | 1.0000 | 0.8889 | 0.9412 | 0.7387 | 2.9483 | 0.0000/1.0000 |
| c10 | mai | manh | drivable | 0.9091 | 1.0000 | 0.9524 | 0.8614 | N/A | 0.0000/0.0000 |
| c10 | mai | manh | traffic_light | 0.2667 | 0.4000 | 0.3200 | 0.5738 | N/A | 0.0000/0.0000 |
| c10 | mai | manh | traffic_sign | 0.5946 | 0.5946 | 0.5946 | 0.8264 | N/A | 0.0000/0.0000 |
| c10 | mai | manh | crosswalk | N/A | 0.0000 | 0.0000 | N/A | N/A | N/A/N/A |
| c10 | mai | thuong | lane | 0.6500 | 0.6500 | 0.6500 | 0.7360 | 2.2861 | 0.0000/0.0000 |
| c10 | mai | thuong | drivable | 0.9091 | 1.0000 | 0.9524 | 0.9069 | N/A | 0.0000/0.0000 |
| c10 | mai | thuong | traffic_light | 0.3000 | 0.3000 | 0.3000 | 0.5321 | N/A | 0.0000/0.0000 |
| c10 | mai | thuong | traffic_sign | 0.5405 | 0.4167 | 0.4706 | 0.7941 | N/A | 0.0000/0.0000 |
| c10 | mai | thuong | crosswalk | N/A | N/A | N/A | N/A | N/A | N/A/N/A |
| c10 | manh | thuong | lane | 0.5556 | 0.6250 | 0.5882 | 0.6917 | 3.0128 | 1.0000/0.0000 |
| c10 | manh | thuong | drivable | 1.0000 | 1.0000 | 1.0000 | 0.9111 | N/A | 0.0000/0.0000 |
| c10 | manh | thuong | traffic_light | 0.5750 | 0.3833 | 0.4600 | 0.7296 | N/A | 0.0000/0.0000 |
| c10 | manh | thuong | traffic_sign | 0.7838 | 0.6042 | 0.6824 | 0.6952 | N/A | 0.0000/0.0000 |
| c10 | manh | thuong | crosswalk | 0.0000 | N/A | 0.0000 | N/A | N/A | N/A/N/A |

## Attribute agreement (per pair, per clip)
| Clip | A | B | Class | Attribute | N | Agreement | Kappa |
|---|---|---|---|---|---:|---:|---:|
| c08 | mai | manh | lane | style | 11 | 1.0000 | N/A |
| c08 | mai | manh | lane | color | 11 | 1.0000 | N/A |
| c08 | mai | manh | lane | position | 11 | 1.0000 | N/A |
| c08 | mai | manh | lane | kind | 11 | 1.0000 | N/A |
| c08 | mai | manh | drivable | area_type | 0 | N/A | N/A |
| c08 | mai | manh | traffic_light | color | 0 | N/A | N/A |
| c08 | mai | manh | traffic_light | type | 0 | N/A | N/A |
| c08 | mai | manh | traffic_light | facing | 0 | N/A | N/A |
| c08 | mai | manh | traffic_sign | group | 70 | 0.0000 | 0.0000 |
| c08 | mai | manh | traffic_sign | facing | 70 | 1.0000 | N/A |
| c08 | mai | thuong | lane | style | 5 | 1.0000 | N/A |
| c08 | mai | thuong | lane | color | 5 | 1.0000 | N/A |
| c08 | mai | thuong | lane | position | 5 | 1.0000 | N/A |
| c08 | mai | thuong | lane | kind | 5 | 1.0000 | N/A |
| c08 | mai | thuong | drivable | area_type | 40 | 1.0000 | 1.0000 |
| c08 | mai | thuong | traffic_light | color | 0 | N/A | N/A |
| c08 | mai | thuong | traffic_light | type | 0 | N/A | N/A |
| c08 | mai | thuong | traffic_light | facing | 0 | N/A | N/A |
| c08 | mai | thuong | traffic_sign | group | 70 | 0.0000 | 0.0000 |
| c08 | mai | thuong | traffic_sign | facing | 70 | 1.0000 | N/A |
| c08 | manh | thuong | lane | style | 7 | 1.0000 | N/A |
| c08 | manh | thuong | lane | color | 7 | 1.0000 | N/A |
| c08 | manh | thuong | lane | position | 7 | 1.0000 | N/A |
| c08 | manh | thuong | lane | kind | 7 | 1.0000 | N/A |
| c08 | manh | thuong | drivable | area_type | 20 | 1.0000 | N/A |
| c08 | manh | thuong | traffic_light | color | 0 | N/A | N/A |
| c08 | manh | thuong | traffic_light | type | 0 | N/A | N/A |
| c08 | manh | thuong | traffic_light | facing | 0 | N/A | N/A |
| c08 | manh | thuong | traffic_sign | group | 84 | 0.6548 | 0.0000 |
| c08 | manh | thuong | traffic_sign | facing | 84 | 1.0000 | N/A |
| c10 | mai | manh | lane | style | 40 | 1.0000 | N/A |
| c10 | mai | manh | lane | color | 40 | 1.0000 | N/A |
| c10 | mai | manh | lane | position | 40 | 1.0000 | 1.0000 |
| c10 | mai | manh | lane | kind | 40 | 1.0000 | N/A |
| c10 | mai | manh | drivable | area_type | 20 | 1.0000 | N/A |
| c10 | mai | manh | traffic_light | color | 16 | 0.0625 | 0.0000 |
| c10 | mai | manh | traffic_light | type | 16 | 1.0000 | N/A |
| c10 | mai | manh | traffic_light | facing | 16 | 1.0000 | N/A |
| c10 | mai | manh | traffic_sign | group | 22 | 0.0000 | 0.0000 |
| c10 | mai | manh | traffic_sign | facing | 22 | 1.0000 | N/A |
| c10 | mai | thuong | lane | style | 26 | 1.0000 | N/A |
| c10 | mai | thuong | lane | color | 26 | 1.0000 | N/A |
| c10 | mai | thuong | lane | position | 26 | 1.0000 | 1.0000 |
| c10 | mai | thuong | lane | kind | 26 | 1.0000 | N/A |
| c10 | mai | thuong | drivable | area_type | 20 | 1.0000 | N/A |
| c10 | mai | thuong | traffic_light | color | 18 | 0.6667 | 0.0000 |
| c10 | mai | thuong | traffic_light | type | 18 | 1.0000 | N/A |
| c10 | mai | thuong | traffic_light | facing | 18 | 1.0000 | N/A |
| c10 | mai | thuong | traffic_sign | group | 20 | 0.0000 | 0.0000 |
| c10 | mai | thuong | traffic_sign | facing | 20 | 1.0000 | N/A |
| c10 | manh | thuong | lane | style | 25 | 1.0000 | N/A |
| c10 | manh | thuong | lane | color | 25 | 1.0000 | N/A |
| c10 | manh | thuong | lane | position | 25 | 1.0000 | 1.0000 |
| c10 | manh | thuong | lane | kind | 25 | 1.0000 | N/A |
| c10 | manh | thuong | drivable | area_type | 20 | 1.0000 | N/A |
| c10 | manh | thuong | traffic_light | color | 23 | 1.0000 | N/A |
| c10 | manh | thuong | traffic_light | type | 23 | 1.0000 | N/A |
| c10 | manh | thuong | traffic_light | facing | 23 | 1.0000 | N/A |
| c10 | manh | thuong | traffic_sign | group | 29 | 1.0000 | 1.0000 |
| c10 | manh | thuong | traffic_sign | facing | 29 | 1.0000 | N/A |

## Three lowest F1 groups (review actual frames in disagreements.csv)
- c08 / mai vs manh / drivable: 0.0000
- c10 / mai vs manh / crosswalk: 0.0000
- c10 / manh vs thuong / crosswalk: 0.0000

## Temporal review
- ID switch candidates: 6 (pairwise events, not unique physical objects).
- Flicker candidates: 1 (confirm against images; confirmed count not measured).
- Image shapes have no persistent track IDs: temporal metrics unavailable for those annotators and pairwise ID switches involving them. Missing track XML dimensions cannot be verified.
- Different numeric IDs across annotators are not errors. Only changes of matched IDs in consecutive frames are flagged.
- Polygon/polyline interpolation is an approximation if keyframes are sparse. Prefer CVAT export containing all visible frames.
- N/A: no denominator or kappa undefined for constant categories. Missing attributes excluded, listed separately.
- Scene type and confirmed edge cases must be filled by team. Shared prelabels may inflate agreement.
