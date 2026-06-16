# 同方泰德水印替换工具 v3.3

自动将维保照片中的旧水印替换为**同方泰德**水印（logo + 标题 + 维保单位）。

## 文件说明

```
watermark_replacer.py        # 主程序
header_tongfangtaider.jpg    # 顶部素材图（仅用于裁出左侧 logo）
bar_tongfangtaider.jpg       # 旧版底部素材图（v3.3 起不再使用，保留仅为兼容）
```

## 安装依赖

```bash
pip install -r requirements.txt
```

## 使用方法

```bash
# 单张（--site 和 --unit 为必填参数）
python watermark_replacer.py photo.jpg --site "中国农业银行北方数据中心" --unit "同方泰德国际科技（北京）有限公司"

# 批量
python watermark_replacer.py *.jpg --site "..." --unit "..." -o ./my_output

# 手动指定中文字体（自动查找失败时使用）
python watermark_replacer.py photo.jpg --site "..." --unit "..." --font "C:\Windows\Fonts\msyh.ttc"
```

`--unit` 不需要自己加"维保单位："前缀，程序会自动加上。

## v3.3 更新说明（重要，不兼容 v3.2 旧用法）

v3.2 是把"预先画好文字的固定图片"强制拉伸塞进检测到的水印框里。当新单位
名称比旧的长、需要换行时，预渲染图和实际检测框的高度不匹配，文字会被
挤压变形（看起来像边框装不下内容）。

v3.3 改为：

1. 只从 `header_tongfangtaider.jpg` 裁出左侧 logo 图标，按比例缩放（不拉伸变形）。
2. 标题、维保单位文字实时绘制，自动从大字号往小尝试，优先单行显示；
   单行实在放不下才换两行，并重新计算字号让两行都能完整放进框内。

因此 v3.3 起 `--site` / `--unit` 为必填项，不再支持只传图片路径就运行。

## 中文字体

程序运行时需要系统里有中文字体来绘制文字，会按顺序自动查找：

```
C:\Windows\Fonts\msyhbd.ttc   微软雅黑 Bold
C:\Windows\Fonts\msyh.ttc     微软雅黑
C:\Windows\Fonts\simhei.ttf   黑体
```

正常的中文 Windows 系统都自带以上字体，无需额外配置。如果找不到，
程序会报错提示，可用 `--font "字体文件路径"` 手动指定。

字体查找逻辑只依赖系统标准路径，与是否打包成 exe 无关，打包后同样有效。

## 检测原理

通过识别照片中的半透明白色/蓝色水印卡片精确定位水印区域，再在卡片
内部分别找顶部蓝色标题区和底部蓝色维保单位栏的位置和尺寸。

## EXE 生成

上传所有文件后，点击仓库 **Actions** 标签，等待自动打包完成，
在 Artifacts 中下载 `watermark_replacer_exe.zip`。

打包出的 exe 用法和上面 python 命令一致，例如：

```
watermark_replacer.exe photo.jpg --site "中国农业银行北方数据中心" --unit "同方泰德国际科技（北京）有限公司"
```
