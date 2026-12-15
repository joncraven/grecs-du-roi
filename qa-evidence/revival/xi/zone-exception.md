# xi zone exception (t_79c78fd6 P3b)

Class B physical-scale master (1 ICDAR px = 1000/147 upm): ink spans
y -116 .. +707 upm. The frozen zone is -211 .. +565; the top +707 is a
ZONE EXCEPTION recorded here per tools/revival_trace.py policy.

Justification: xi is the deepest minuscule in the corpus (median body
104 px = 2.48 xh, measured on all 5 exemplars). Class-B keeps its TRUE
height (squashing to class-A would erase the three-tier xi anatomy that
is its identity: top arc near ascender zone, mid body, deep S tail).
The tail (-116) stays inside the frozen descender zone; only the top
arc exceeds ascenderZoneP90=565 by 142 upm. This mirrors the source:
the exemplar punches themselves carry the top arc ~10px above the
x-height band at corpus scale (see consensus_vote.png).

Specimen: specimen.png | IoU 0.743/0.737/0.264/0.711/0.723 vs
exemplar-vs-exemplar median 0.605 | verdict ACCEPT (vision-QC'd).
