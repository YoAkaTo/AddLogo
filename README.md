# AddLogo

**一款完全在本地运行的 Windows 图片文字水印工具。** 选择图片、输入水印文字、调整样式，然后把处理后的图片保存到电脑。整个过程不需要联网，也不会上传任何图片。

![AddLogo 界面](docs/app_screenshot.png)

## 直接启动

1. 打开 `E:\03_Installation package\AddLogo`。
2. 双击 **`AddLogo.exe`**。
3. 如果 Windows SmartScreen 弹出提示，点击「更多信息」→「仍要运行」。这是本地未签名程序的常规提示，不影响使用。

也可以双击 `启动 AddLogo.bat` 启动。

> `AddLogo.exe` 必须和同目录下的 `_internal` 文件夹放在一起，请勿只移动或删除 exe。整个 `AddLogo` 文件夹可以直接复制到其他 Windows 电脑使用。

**系统要求：** Windows 10 / 11（64 位）。运行时不需要安装 Python，也不需要联网。

## 使用方法

1. **选择图片**：点击左侧「选择本地图片」，或点击预览区中央的按钮。快捷键 `Ctrl+O`。
2. **输入水印**：在「水印文字」中输入内容，例如 `© 2026 AddLogo`。
3. **调整样式**：可以修改字体、字号、颜色、不透明度、旋转角度；点击九宫格设置水印位置，或开启「平铺整图」。
4. **预览与对比**：点右上角的「水印效果 / 原图」随时对比。预览会按画布大小缩放，导出始终使用原图分辨率。
5. **保存图片**：点击「保存水印图片」，选择输出位置和格式。快捷键 `Ctrl+S`。

保存时的默认文件名是 `原文件名_watermarked.格式`，不会覆盖原图。

### 支持格式

- **可打开：** JPG、JPEG、PNG、WebP、BMP、TIFF、GIF（取第一帧）
- **可保存：** JPG、PNG、WebP、BMP

JPG、WebP 使用高质量导出；PNG 会保留透明区域。处理超大图片时，预览是缩放后的画面，但保存文件仍是原始像素尺寸。

## 本地与隐私

- 程序不包含任何联网、上传、遥测或远程服务调用。
- 图片读取、水印绘制和保存全部在本机完成。
- 原图只读不改，水印写入新文件。

## 项目结构

```text
AddLogo/
├─ AddLogo.exe              可直接运行的 Windows 程序
├─ _internal/               exe 运行所需的 Python / Pillow / Tk 资源
├─ 启动 AddLogo.bat          可选启动脚本
├─ assets/                  图标与界面插画
├─ app.py                   桌面界面与交互
├─ ui_widgets.py            自绘界面控件
├─ watermark_engine.py      水印绘制、图片读取与保存
├─ theme.py                 配色与字体
├─ docs/                    界面截图
├─ tests/                   自动化测试
├─ tools/make_assets.py     图标和插画生成脚本
├─ build.ps1                重新打包脚本
├─ requirements.txt         源码运行依赖
├─ requirements-dev.txt     打包工具依赖
└─ version_info.txt         Windows 文件版本信息
```

## 从源码运行

需要 Windows、Python 3.10+（建议 64 位）和 Pillow：

```powershell
cd "E:\03_Installation package\AddLogo"
python -m pip install -r requirements.txt
python app.py
```

`tkinter` 随 Windows 版 Python 一起提供。

## 重新打包

安装开发依赖后运行：

```powershell
cd "E:\03_Installation package\AddLogo"
python -m pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

构建脚本会先运行引擎测试和 GUI 冒烟测试，再使用 PyInstaller 重新生成 `AddLogo.exe` 与 `_internal`。如需跳过测试，可加 `-SkipTests`。

单独运行测试：

```powershell
python -m unittest tests.test_engine -v
python tests\ui_smoke.py
```

## 使用建议

- 白色水印在浅色照片上可能不够醒目，可以换成深色，或提高不透明度。
- 「平铺整图」适合需要覆盖全图的版权标记；普通署名用九宫格定位即可。
- 导出后请用系统图片查看器或图片编辑器打开确认；程序本身不修改原图。

## 版本

AddLogo 1.0 · 2026
