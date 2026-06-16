#!/usr/bin/env python3
"""
水印替换程序 v3.3
────────────────────────────────────────────────────────────────
v3.3 修复说明（重要）：
  v3.2 的问题：顶部/底部替换图是"预先画好文字的固定图片"，程序检测到原图
  水印框的尺寸后，直接把这张固定图片【强制拉伸】塞进框里。
  如果原始照片里的单位名/标题是一行（框很矮），换成新单位名后文字变成了
  两行（因为新图片本来就是按两行画的），两行内容被硬压扁进一行的高度里，
  看起来就是文字挤在一起、边框"装不下"内容、视觉上很扭曲（用户反馈的
  "边框还是突出来了"）。

  v3.3 改动：不再使用预先画好文字的整张图。而是：
    1. 只从 header 图里【裁出 logo 部分】（左侧白底logo+小标题），按原始比例
       缩放，不再拉伸变形。
    2. 标题 / 维保单位 文字改为【实时绘制】，并自动收缩字号，
       优先保证单行显示；如果实在太长单行放不下，再自动换成两行，
       并重新计算合适的字号，保证两行也能完整地待在检测到的框高度内，
       不会再出现挤压变形或文字超框的问题。

依赖：pip install Pillow numpy
用法：
  python watermark_replacer.py photo.jpg --site "中国农业银行北方数据中心" --unit "同方泰德国际科技（北京）有限公司"
  python watermark_replacer.py *.jpg --site "..." --unit "..." -o ./my_output

如果不传 --site / --unit，会使用 --header/--bar 图片里裁出的默认文案
（仅 logo 区域生效，标题/单位文字必须用 --site/--unit 指定，否则报错提示）。
────────────────────────────────────────────────────────────────
"""

import sys, os, glob, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# exe 打包后 sys.executable 指向 exe 本身，脚本运行时用 __file__
if getattr(sys, "frozen", False):
    _DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULT_HEADER = os.path.join(_DIR, "header_tongfangtaider.jpg")
DEFAULT_BAR    = os.path.join(_DIR, "bar_tongfangtaider.jpg")
DEFAULT_OUT    = os.path.join(_DIR, "output")

BLUE = (22, 110, 253)        # 品牌蓝（从原素材图采样得到）
WHITE_TEXT = (255, 255, 255)

# 常见中文字体候选路径（Windows / Linux），找不到就报错提示用户用 --font 指定
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",   # 微软雅黑 Bold（Windows 常见）
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",   # 黑体
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def resolve_font(font_arg):
    candidates = ([font_arg] if font_arg else []) + FONT_CANDIDATES
    for p in candidates:
        if p and os.path.exists(p):
            return p
    print("错误：找不到可用的中文字体文件，请用 --font 指定一个 .ttf/.ttc 路径")
    sys.exit(1)


# ════════════════════════════════════════════════════════════════
# 检测（与 v3.2 相同，负责定位 header_box / bar_box 的位置和尺寸）
# ════════════════════════════════════════════════════════════════

def find_card_and_regions(arr, w, h):
    """
    1. 检测半透明白色/蓝色卡片块（整个水印区域）
    2. 在卡片内找顶部蓝色区和底部蓝色区
    返回 (header_box, bar_box)，均为 (x1,y1,x2,y2)
    """
    search_x2 = int(w * 0.65)
    search_y1 = int(h * 0.50)

    card_rows = []
    for y in range(search_y1, h):
        row = arr[y, 5:search_x2].astype(float)
        r, g, b = row[:,0], row[:,1], row[:,2]
        mn = np.minimum(np.minimum(r,g),b)
        mx = np.maximum(np.maximum(r,g),b)
        mask = ((mn > 130) & (mx-mn < 70)) | \
               ((b-r > 25) & (mn > 100))   | \
               ((b-r > 60) & (b > 150))
        if mask.mean() > 0.40:
            card_rows.append(y)

    if not card_rows:
        return None, None

    runs, s = [], card_rows[0]
    for i in range(1, len(card_rows)):
        if card_rows[i] - card_rows[i-1] > 30:
            runs.append((s, card_rows[i-1]))
            s = card_rows[i]
    runs.append((s, card_rows[-1]))

    merged = [list(runs[0])]
    for r in runs[1:]:
        if r[0] - merged[-1][1] < 50:
            merged[-1][1] = r[1]
        else:
            merged.append(list(r))

    cy1, cy2 = max(merged, key=lambda r: r[1]-r[0])
    if cy2 - cy1 < h * 0.05:
        return None, None

    col_scores = []
    for x in range(0, search_x2):
        col = arr[cy1:cy2, x].astype(float)
        r, g, b = col[:,0], col[:,1], col[:,2]
        mn = np.minimum(np.minimum(r,g),b)
        mx = np.maximum(np.maximum(r,g),b)
        mask = ((mn > 130) & (mx-mn < 70)) | \
               ((b-r > 25) & (mn > 100))   | \
               ((b-r > 60) & (b > 150))
        col_scores.append(mask.mean())
    col_scores = np.array(col_scores)
    light_cols = np.where(col_scores > 0.35)[0]
    if len(light_cols) == 0:
        return None, None
    cx1 = int(light_cols[0])
    cx2 = int(light_cols[-1]) + 1

    blue_zones = []
    in_blue, zone_s = False, None
    for y in range(cy1, cy2):
        row = arr[y, cx1:cx2].astype(int)
        blue_r = np.mean(row[:,2] - row[:,0] > 40)
        is_blue = blue_r > 0.35
        if is_blue and not in_blue:
            zone_s = y
            in_blue = True
        elif not is_blue and in_blue:
            blue_zones.append((zone_s, y))
            in_blue = False
    if in_blue and zone_s:
        blue_zones.append((zone_s, cy2))

    if len(blue_zones) < 2:
        return None, None

    top_y1_raw, top_y2 = blue_zones[0]
    top_y1 = top_y1_raw
    for y in range(top_y1_raw - 1, cy1 - 1, -1):
        col = arr[y, cx1:cx1 + max(1, (cx2-cx1)//3)].astype(float)
        if (np.minimum(np.minimum(col[:,0],col[:,1]),col[:,2]) > 200).mean() > 0.5:
            top_y1 = y
        else:
            break

    header_box = (cx1, top_y1, cx2, top_y2)

    bot_y1, bot_y2 = blue_zones[-1]
    bar_box = (cx1, bot_y1, cx2, bot_y2)

    return header_box, bar_box


# ════════════════════════════════════════════════════════════════
# 素材：从 header 图裁出 logo（保持比例，不再整张拉伸）
# ════════════════════════════════════════════════════════════════

def extract_logo(header_img):
    """从 header_tongfangtaider.jpg 中裁出左侧白底 logo 部分（白色→蓝色的分界列）"""
    arr = np.array(header_img.convert("RGB"))
    h, w = arr.shape[:2]
    y = h // 2
    row = arr[y].astype(int)
    is_white = np.minimum(np.minimum(row[:,0],row[:,1]),row[:,2]) > 200
    is_blue  = (row[:,2] - row[:,0] > 60)
    edge = None
    for x in range(w-1):
        if is_white[x] and is_blue[x+1]:
            edge = x+1
            break
    if edge is None:
        edge = int(w*0.23)  # 兜底：按经验比例
    return header_img.crop((0, 0, edge, h))


# ════════════════════════════════════════════════════════════════
# 动态文字渲染：自动收缩字号，优先单行，单行放不下再换行
# ════════════════════════════════════════════════════════════════

def _text_size(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2]-bbox[0], bbox[3]-bbox[1], bbox[1]

def fit_text_lines(draw, text, max_w, max_h, font_path, max_size=300, min_size=14):
    """
    先尝试单行：从大到小找一个字号，使单行宽度<=max_w 且高度<=max_h。
    如果字号缩到 min_size 单行仍然超宽，则二分尝试把文字拆成两行
    （按字符数对半拆，中文不依赖空格），再找一个能让两行都不超宽、
    且两行总高（含行间距）不超过 max_h 的字号。
    返回 (font, lines, line_height)
    """
    size = max_size
    while size >= min_size:
        font = ImageFont.truetype(font_path, size)
        tw, th, _ = _text_size(draw, text, font)
        if tw <= max_w and th <= max_h:
            return font, [text], th
        size -= 2

    # 单行放不下，尝试两行（按字符数从中间往两边找一个较均衡的断点）
    n = len(text)
    if n < 2:
        font = ImageFont.truetype(font_path, min_size)
        return font, [text], _text_size(draw, text, font)[1]

    best = None
    for split in range(max(1, n//2 - 4), min(n-1, n//2 + 5)):
        l1, l2 = text[:split], text[split:]
        size = max_size
        while size >= min_size:
            font = ImageFont.truetype(font_path, size)
            w1, h1, _ = _text_size(draw, l1, font)
            w2, h2, _ = _text_size(draw, l2, font)
            line_gap = int(size * 0.25)
            total_h = h1 + h2 + line_gap
            if w1 <= max_w and w2 <= max_w and total_h <= max_h:
                cand = (size, l1, l2, font, h1, h2, line_gap)
                if best is None or cand[0] > best[0]:
                    best = cand
                break
            size -= 2

    if best is None:
        # 实在放不下：用最小字号硬两行（极端长名称兜底，至少不会比v3.2更差）
        split = n // 2
        font = ImageFont.truetype(font_path, min_size)
        return font, [text[:split], text[split:]], _text_size(draw, text[:split], font)[1]

    size, l1, l2, font, h1, h2, line_gap = best
    return font, [l1, l2], (h1, h2, line_gap)


def render_header(box_w, box_h, logo_img, title_text, font_path):
    img = Image.new("RGB", (box_w, box_h), BLUE)
    # logo 保持原始比例缩放（按目标高度），不拉伸变形
    logo_w = max(1, int(logo_img.width * box_h / logo_img.height))
    logo_resized = logo_img.resize((logo_w, box_h), Image.LANCZOS)
    img.paste(logo_resized, (0, 0))

    draw = ImageDraw.Draw(img)
    pad_x = max(10, int(box_w * 0.015))
    text_x0 = logo_w + pad_x
    max_w = box_w - text_x0 - pad_x
    max_h = int(box_h * 0.82)

    font, lines, hinfo = fit_text_lines(draw, title_text, max_w, max_h, font_path)

    if len(lines) == 1:
        tw, th, off = _text_size(draw, lines[0], font)
        y = (box_h - th) // 2 - off
        draw.text((text_x0, y), lines[0], font=font, fill=WHITE_TEXT)
    else:
        h1, h2, gap = hinfo
        total = h1 + h2 + gap
        y0 = (box_h - total) // 2
        _, _, off1 = _text_size(draw, lines[0], font)
        _, _, off2 = _text_size(draw, lines[1], font)
        draw.text((text_x0, y0 - off1), lines[0], font=font, fill=WHITE_TEXT)
        draw.text((text_x0, y0 + h1 + gap - off2), lines[1], font=font, fill=WHITE_TEXT)
    return img


def render_bar(box_w, box_h, text, font_path):
    img = Image.new("RGB", (box_w, box_h), BLUE)
    draw = ImageDraw.Draw(img)
    pad_x = max(10, int(box_w * 0.012))
    max_w = box_w - pad_x * 2
    max_h = int(box_h * 0.86)

    font, lines, hinfo = fit_text_lines(draw, text, max_w, max_h, font_path)

    if len(lines) == 1:
        tw, th, off = _text_size(draw, lines[0], font)
        y = (box_h - th) // 2 - off
        draw.text((pad_x, y), lines[0], font=font, fill=WHITE_TEXT)
    else:
        h1, h2, gap = hinfo
        total = h1 + h2 + gap
        y0 = (box_h - total) // 2
        _, _, off1 = _text_size(draw, lines[0], font)
        _, _, off2 = _text_size(draw, lines[1], font)
        draw.text((pad_x, y0 - off1), lines[0], font=font, fill=WHITE_TEXT)
        draw.text((pad_x, y0 + h1 + gap - off2), lines[1], font=font, fill=WHITE_TEXT)
    return img


# ════════════════════════════════════════════════════════════════
# 单图处理
# ════════════════════════════════════════════════════════════════

def process_image(input_path, output_path, logo_img, site_text, unit_text, font_path):
    try:
        img = Image.open(input_path).convert("RGB")
        arr = np.array(img)
        w, h = img.size
        print(f"  尺寸: {w}×{h}")

        header_box, bar_box = find_card_and_regions(arr, w, h)

        if header_box is None:
            print("  ⚠ 未检测到顶部水印区域，跳过")
            return False
        if bar_box is None:
            print("  ⚠ 未检测到底部水印区域，跳过")
            return False

        hx1,hy1,hx2,hy2 = header_box
        bx1,by1,bx2,by2 = bar_box
        print(f"  顶部: ({hx1},{hy1})-({hx2},{hy2})  {hx2-hx1}×{hy2-hy1}px")
        print(f"  底部: ({bx1},{by1})-({bx2},{by2})  {bx2-bx1}×{by2-by1}px")

        header_img = render_header(hx2-hx1, hy2-hy1, logo_img, site_text, font_path)
        bar_img    = render_bar(bx2-bx1, by2-by1, unit_text, font_path)

        out = img.copy()
        out.paste(header_img, (hx1, hy1))
        out.paste(bar_img,    (bx1, by1))

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        out.save(output_path, quality=95)
        print(f"  ✓ {output_path}")
        return True

    except Exception as e:
        import traceback
        print(f"  ✗ 失败: {e}")
        traceback.print_exc()
        return False


# ════════════════════════════════════════════════════════════════
# 主程序
# ════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="同方泰德水印替换工具 v3.3（自动收缩字号，不再硬拉伸变形）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python watermark_replacer.py photo.jpg --site "中国农业银行北方数据中心" --unit "同方泰德国际科技（北京）有限公司"
  python watermark_replacer.py *.jpg --site "..." --unit "..." -o ./my_output
        """)
    parser.add_argument("inputs",            nargs="+",              help="输入图片（支持 *.jpg 通配符）")
    parser.add_argument("-o","--output-dir", default=DEFAULT_OUT,    help="输出目录（默认: ./output）")
    parser.add_argument("--suffix",          default="",             help="文件名后缀")
    parser.add_argument("--header",          default=DEFAULT_HEADER, help="顶部素材图（仅用于裁出logo，标题文字请用--site指定）")
    parser.add_argument("--bar",             default=DEFAULT_BAR,    help="（v3.3起不再使用，保留兼容旧参数）")
    parser.add_argument("--site",            required=True,          help="顶部标题文字，例如：中国农业银行北方数据中心")
    parser.add_argument("--unit",            required=True,          help="维保单位文字（不用加“维保单位：”前缀，会自动加）")
    parser.add_argument("--font",            default=None,           help="中文字体文件路径(.ttf/.ttc)，不传则自动从常见路径里找")
    args = parser.parse_args()

    EXT = {".jpg",".jpeg",".png",".bmp",".webp"}
    files = []
    for p in args.inputs:
        matched = glob.glob(p)
        files.extend(matched if matched else ([p] if os.path.isfile(p) else []))
    files = [f for f in files if os.path.splitext(f)[1].lower() in EXT]

    if not files:
        print("错误：没有找到有效图片"); sys.exit(1)

    if not os.path.exists(args.header):
        print(f"错误：顶部素材图不存在 → {args.header}"); sys.exit(1)

    font_path = resolve_font(args.font)
    header_src = Image.open(args.header).convert("RGB")
    logo_img = extract_logo(header_src)
    os.makedirs(args.output_dir, exist_ok=True)

    unit_text = "维保单位：" + args.unit

    print(f"字体:       {font_path}")
    print(f"Logo 尺寸:  {logo_img.size[0]}×{logo_img.size[1]}")
    print(f"标题文字:   {args.site}")
    print(f"单位文字:   {unit_text}")
    print(f"输出目录:   {os.path.abspath(args.output_dir)}")
    print(f"共 {len(files)} 张\n{'─'*40}")

    ok = fail = 0
    for i, src in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {os.path.basename(src)}")
        base, ext = os.path.splitext(os.path.basename(src))
        dst = os.path.join(args.output_dir, base + args.suffix + ext)
        if process_image(src, dst, logo_img, args.site, unit_text, font_path):
            ok += 1
        else:
            fail += 1

    print(f"{'─'*40}\n完成：成功 {ok} 张，失败 {fail} 张")
    print(f"输出目录：{os.path.abspath(args.output_dir)}")

if __name__ == "__main__":
    main()
