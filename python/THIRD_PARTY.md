# Python 版第三方组件

本版游戏主创为 Owfulw 哦好风。原作与像素素材归 Dirk Plate 等原作者，C++ 移植归 Lukas Dürrenberger（eXpl0it3r），项目沿用 CC BY 4.0。原署名见 README.upstream.md，音频来源见 AUDIO_CREDITS.md。

Windows 包包含 Python 3.12.14、pygame-ce 2.5.8 及其 SDL 相关运行库，使用 PyInstaller 6.22.3 的启动器。Python 许可、pygame-ce 的 LGPL v2.1、SDL 与音频/图像解码组件的许可，以及 PyInstaller 的许可与启动器例外均随 licenses 文件夹提供。pygame-ce 2.5.8 对应源码位于 sources/pygame_ce-2.5.8.tar.gz，来自 PyPI 官方版本文件并核对该版本公布的 SHA256。SDL 相关组件的原始项目链接保存在随附许可文本中。

独立包中的 pygame 动态扩展和 SDL 动态库位于 _internal 文件夹，可使用对应 ABI 的版本进行替换。游戏源码包提供 Python 游戏代码、静态配置、美术和音频，第三方组件继续适用各自许可。
