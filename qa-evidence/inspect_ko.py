import ufoLib2
f = ufoLib2.Font.open('revival/ufo/GrecsDuRoi.ufo')
drawn = [g.name for g in f if len(g.contours) > 0 and g.name != '.notdef']
ko = ['Gamma','Epsilon','Eta','Theta','Kappa','Lambda','Mu','Nu','Pi','Upsilon','Lambda.titling','Tau.titling']
print('=== KO glyph presence in UFO ===')
for k in ko:
    g = f[k] if k in f else None
    if g is None:
        print(f'{k:16s} ABSENT')
    else:
        print(f'{k:16s} contours={len(g.contours)} width={g.width} uni={getattr(g,"unicode",None)}')
print('=== total drawn glyphs ===', len(drawn))
print(sorted(drawn))
