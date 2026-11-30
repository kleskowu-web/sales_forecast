import os, re, glob
from pptx import Presentation
from pptx.util import Inches, Emu
from PIL import Image

# 圖片資料夾
folder = "/home/klesko/下載/訂貨優化/claude code/0715"
output = os.path.join(folder, "投影片.pptx")

# 依檔名中的數字排序
def num_key(path):
    nums = re.findall(r'\d+', os.path.basename(path))
    return [int(n) for n in nums] if nums else [0]

pngs = sorted(glob.glob(os.path.join(folder, "*.png")), key=num_key)
if not pngs:
    raise SystemExit("找不到 PNG 檔案")

# 用 16:9 版面
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
SW, SH = prs.slide_width, prs.slide_height
blank = prs.slide_layouts[6]

for p in pngs:
    slide = prs.slides.add_slide(blank)
    iw, ih = Image.open(p).size
    # 等比例縮放並置中
    scale = min(SW / iw, SH / ih)
    w, h = int(iw * scale), int(ih * scale)
    left, top = int((SW - w) / 2), int((SH - h) / 2)
    slide.shapes.add_picture(p, Emu(left), Emu(top), Emu(w), Emu(h))
    print("加入:", os.path.basename(p))

prs.save(output)
print("完成 ->", output)