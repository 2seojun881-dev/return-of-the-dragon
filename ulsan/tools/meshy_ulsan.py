#!/usr/bin/env python3
"""울산 드라이브 · Meshy 로 거리 소품 만들기 (건물, 가로수, 보행자).
python3 meshy_ulsan.py KEY      -> ulsan/models/KEY.glb  (보행자는 KEY_walk.glb 도)
API 키는 환경의 api.meshy.ai 자격 증명(프록시가 붙임)을 씁니다."""
import os, sys, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'tools', 'meshy'))
import meshy_gen as M
OUT = os.path.join(HERE, '..', 'models')
JOBS = {
 'shop_a': dict(poly=9000, tex=1024, prompt='Korean urban commercial building, 5 stories, white and light grey tile facade, regular rows of rectangular aluminium windows on every floor, '
               'ground floor glass shop fronts with colorful Korean signboards above them, flat roof with a small rooftop water tank and railing, boxy footprint, realistic, photorealistic city asset, single building, no ground'),
 'shop_b': dict(poly=9000, tex=1024, prompt='Korean 4 story mixed-use neighborhood building, beige brick facade, horizontal bands of blue tinted glass windows, ground floor convenience store and cafe with awnings and Korean signs, '
               'flat concrete roof with parapet, boxy footprint, realistic, photorealistic city asset, single building, no ground'),
 'tree':   dict(poly=4000, tex=512, prompt='Korean zelkova street tree, single straight grey trunk, full rounded dense green leafy canopy, about 8 meters tall, realistic, photorealistic, single tree, no ground, no pot'),
 'walker': dict(poly=8000, tex=512, rig=1.72, prompt='Korean young adult pedestrian, casual navy jacket over white t-shirt, blue jeans, white sneakers, short black hair, realistic proportions, standing in A-pose, arms slightly away from body, full body, realistic, photorealistic'),
}
GT = ['npx', '-y', '@gltf-transform/cli@4']
def tidy(src, dst, tex):
    M.shrink_textures(src, tex)
    subprocess.run(GT + ['weld', src, src], capture_output=True, timeout=600)
    subprocess.run(GT + ['prune', src, dst], check=True, capture_output=True, timeout=600)
    print('  %s %.0f KB' % (os.path.basename(dst), os.path.getsize(dst) / 1024))
def main(key):
    j = JOBS[key]; work = tempfile.mkdtemp()
    t, tid = M.text_to_3d(j['prompt'], 'realistic', j['poly'], None, refine=True, model='meshy-5')
    src = M.download(t['model_urls']['glb'], os.path.join(work, 'model.glb'))
    if not j.get('rig'):
        tidy(src, os.path.join(OUT, key + '.glb'), j['tex']); return
    import base64
    uri = 'data:application/octet-stream;base64,' + base64.b64encode(open(src, 'rb').read()).decode()
    rid = M.api('POST', '/openapi/v1/rigging', {'model_url': uri, 'height_meters': j['rig']})['result']
    r = M.wait('/openapi/v1/rigging/' + rid, '리깅'); r = r.get('result') or r
    rig = M.download(r['rigged_character_glb_url'], os.path.join(work, 'rigged.glb'))
    tidy(rig, os.path.join(OUT, key + '.glb'), j['tex'])
    ba = r.get('basic_animations') or {}
    if ba.get('walking_glb_url'):
        w = M.download(ba['walking_glb_url'], os.path.join(work, 'walk.glb'))
        M.anim_only(w, os.path.join(OUT, key + '_walk.glb')); print('  walk clip ok')
if __name__ == '__main__':
    main(sys.argv[1])
