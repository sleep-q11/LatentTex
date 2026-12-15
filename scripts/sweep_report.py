"""Build a local interactive report next to the measured images (no CDN)."""

import csv
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "outputs/runs/rgb_sweep"


def comparison(rows):
    """One fixed file budget, three different allocations of latent capacity."""
    canvas = Image.new("RGB", (1096, 700), "#f3f6f9")
    draw = ImageDraw.Draw(canvas)
    ink = "#193149"
    draw.text((16, 10), "LatentTex   /   2,067 bytes per image", fill=ink, font_size=27)
    draw.text((16, 49), "Seed 42    |    Same LTX file size including header    |    Decoder excluded",
              fill="#385b72", font_size=16)
    for j, title in enumerate(["Original", "8 channels / 8 bit", "16 channels / 4 bit", "32 channels / 2 bit"]):
        draw.text((16+269*j, 83), title, fill=ink, font_size=18)
    for i, sample in enumerate(["photo_chelsea", "texture_red_brick"]):
        y = 110 + 295*i
        for j, (width, bits) in enumerate([(0, 0), (8, 8), (16, 4), (32, 2)]):
            x = 16 + 269*j
            if not width:
                path = ROOT / "baselines" / sample / "input.png"
                label = sample.replace("_", " ").title()
            else:
                path = ROOT / f"c{width}_s42" / sample / f"b{bits}.png"
                row = next(r for r in rows if r["image"] == sample and r["seed"] == "42"
                           and r["channels"] == str(width) and r["bits"] == str(bits))
                label = f"{float(row['psnr']):.2f} dB    SSIM {float(row['ssim']):.3f}"
            with Image.open(path) as im:
                canvas.paste(im, (x, y))
            draw.text((x, y + 261), label, fill=ink, font_size=15)
    canvas.save(ROOT / "equal_budget.png")

PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LatentTex · 真实图像与纹理</title>
<style>
body{margin:0 auto;padding:32px 4%;max-width:1200px;background:#f4f6f8;color:#163046;font:16px/1.55 system-ui}
h1,h2,p{margin:6px 0 12px}header{font-weight:bold;letter-spacing:2px;color:#08776e}
section{padding:20px;background:white;border:1px solid #dbe2e7;border-radius:12px;margin:20px 0}
select{font:inherit;color:#163046;border:1px solid #a9bdc7;border-radius:6px;background:white;padding:4px 6px}
label{display:inline-block;margin:0 16px 12px 0}svg{width:100%;display:block}small{color:#536a7a}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}img{width:100%;display:block;border-radius:4px;margin:8px 0}
table{border-collapse:collapse;width:100%;text-align:right;font-variant-numeric:tabular-nums}td,th{padding:6px;border-bottom:1px solid #e5ebef}
button{cursor:pointer;font:inherit;border:0;background:#e6f5f1;color:#075f57;border-radius:6px;padding:3px 8px}
@media(max-width:760px){.grid{grid-template-columns:repeat(2,1fr)}section{padding:10px;overflow:auto}}
</style>
<header>LATENTTEX  /  RGB 01</header><h1>图像质量与存储成本</h1>
<p>16 张训练图 · 8 张留出图 · 3 个种子 · 每个模型训练 300 轮</p>
<section><label>图像类别 <select id="group"><option value="psnr">全部</option><option value="photo_psnr">照片</option><option value="texture_psnr">纹理</option></select></label>
<label>存储口径 <select id="cost"><option value="size">仅潜在文件</option><option value="amortized">8 张共享 Decoder</option><option value="standalone">每张携带 Decoder</option></select></label>
<svg id="chart" viewBox="0 0 970 400"></svg>
<small>横轴为每张图的实际字节数，采用对数刻度。纵轴为重建 PNG 的平均 PSNR。每条线从左到右为 2、4、6、8 位，点击圆点可切换下方样例。类别筛选只改变评分范围。</small></section>
<section id="detail"><h2>逐图比较</h2>
<label>留出图 <select id="image"></select></label>
<label>通道 <select id="width"></select></label>
<label>位数 <select id="bits"></select></label>
<label>种子 <select id="seed"></select></label>
<div class="grid" id="pictures"></div><p id="score"></p>
<small>JPEG 选用文件大小不超过潜在文件的最高候选质量档。连续重建显示为 PNG，标注的 PSNR 使用保存前张量计算。NPZ 使用旧版对称 int8 和 DEFLATE。</small></section>
<section><h2>全部留出图的均值</h2>
<table><thead><tr><th>通道 / 位数</th><th>潜在 B</th><th>共享后 B/图</th><th>PSNR ± 种子标准差</th><th>SSIM</th><th>照片 dB</th><th>纹理 dB</th></tr></thead><tbody id="summary"></tbody></table></section>
<script>
const data=__DATA__, rows=__ROWS__;
const el=id=>document.getElementById(id), val=id=>el(id).value;
const widths=[...new Set(data.map(r=>r.channels))], colors=['#147d75','#2863bc','#bd512b','#8855b3','#90700d'];
function options(id,arr,initial){el(id).replaceChildren(...arr.map(a=>new Option(a,a)));el(id).value=initial}
options('image',[...new Set(rows.map(r=>r.image))],'texture_red_brick');
options('width',widths,32);options('bits',[2,4,6,8,'npz'],4);options('seed',[...new Set(rows.map(r=>r.seed))],42);
function choose(w,b){el('width').value=w;el('bits').value=b;show()}
function show(){
 const r=rows.find(r=>r.image==val('image')&&r.channels==val('width')&&r.bits==val('bits')&&r.seed==val('seed'));
 const base='baselines/'+r.image+'/', dir='c'+r.channels+'_s'+r.seed+'/'+r.image+'/';
 const panels=[['输入图',base+'input.png',r.png_bytes+' B'],['连续重建',dir+'continuous.png',(+r.continuous_psnr).toFixed(2)+' dB'],
 ['量化后重建',dir+(r.bits=='npz'?'legacy':'b'+r.bits)+'.png',r.size+' B · '+(+r.psnr).toFixed(2)+' dB'],
 ['JPEG '+(r.jpeg_q?'Q'+r.jpeg_q:''),r.jpeg_q?base+'q'+r.jpeg_q+'.jpg':'',r.jpeg_q?r.jpeg_bytes+' B · '+(+r.jpeg_psnr).toFixed(2)+' dB':'无候选符合预算']];
 el('pictures').innerHTML=panels.map(([name,src,label])=>'<div><b>'+name+'</b>'+(src?'<img alt="'+name+'" src="'+src+'">':'<br>')+label+'</div>').join('');
 el('score').textContent='SSIM '+(+r.ssim).toFixed(4)+'  ·  Decoder '+r.decoder+' B  ·  8 张共享后每张 '+(+r.amortized).toFixed(1)+' B';
}
function plot(){
 const a=data.filter(r=>r.bits!='npz'), k=val('cost'), m=val('group');
 const l=Math.min(...a.map(r=>Math.log2(r[k]))), h=Math.max(...a.map(r=>Math.log2(r[k])));
 const x=v=>65+770*(Math.log2(v)-l)/(h-l);
 const lo=Math.floor(Math.min(...a.map(r=>r[m]))), hi=Math.ceil(Math.max(...a.map(r=>r[m])))+0.2;
 const y=v=>340-290*(v-lo)/(hi-lo);
 let s='<g font-size="14" fill="#476277"><text x="14" y="22">PSNR (dB)</text>';
 for(let i=0;i<=5;i++){
 let q=lo+(hi-lo)*i/5, b=2**(l+(h-l)*i/5);
 s+='<path stroke="#dce5eb" d="M65 '+y(q)+'H835"/><text x="12" y="'+(y(q)+4)+'">'+q.toFixed(1)+'</text><text text-anchor="middle" x="'+x(b)+'" y="371">'+Math.round(b)+' B</text>';
 }
 widths.forEach((w,i)=>{
 let group=a.filter(r=>r.channels==w);
 s+='<text x="871" y="'+(78+i*36)+'" fill="'+colors[i]+'">'+w+' 通道</text><polyline fill="none" stroke-width="2.4" stroke="'+colors[i]+'" points="'+group.map(r=>x(r[k])+','+y(r[m])).join(' ')+'"/>';
 for(let r of group)s+='<circle style="cursor:pointer" onclick="choose('+w+','+r.bits+')" cx="'+x(r[k])+'" cy="'+y(r[m])+'" r="5.5" fill="'+colors[i]+'"><title>'+w+' × '+r.bits+' bit · '+r[m].toFixed(3)+' dB · '+r[k]+' B</title></circle>';
 });
 el('chart').innerHTML=s+'</g>';
}
el('summary').innerHTML=data.map(r=>'<tr>'+[r.channels+' / '+r.bits,r.size.toFixed(0),r.amortized.toFixed(1),r.psnr.toFixed(3)+' ± '+r.seed_sd.toFixed(3),r.ssim.toFixed(4),r.photo_psnr.toFixed(2),r.texture_psnr.toFixed(2)].map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('');
for(let id of ['image','width','bits','seed'])el(id).onchange=show;
for(let id of ['group','cost'])el(id).onchange=plot;
plot();show();
</script></html>"""


if __name__ == "__main__":
    with (ROOT / "results.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    page = PAGE.replace("__DATA__", (ROOT / "summary.json").read_text(encoding="utf8"))
    page = page.replace("__ROWS__", json.dumps(rows).replace("<", r"\u003c"))
    (ROOT / "report.html").write_text(page, encoding="utf8")
    comparison(rows)
