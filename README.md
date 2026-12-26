# Stillshore 余岸

[下载 Windows 版](https://github.com/Owful/stillshore/releases/download/v0.2.0-python.25/Stillshore-0.2.0-python.25-Windows-x64.zip) · [备用下载](https://github.com/Owful/schiffbruch-zh/releases/tag/v0.2.0-python.25) · [划船与辨礁实机演示](https://github.com/Owful/stillshore/releases/download/v0.2.0-python.24/Stillshore-0.2.0-python.24-coast.mp4) · [游玩指南](python/README.md) · [更新记录](CHANGELOG.md)

一场海难把你送上了荒岛。沿着溪水找一处落脚的地方，搭帐篷，生火，想办法让过路的船看见你。

海滩上散落着四只系着布条的木箱。箱子里是岸灯的零件，还有守灯人写下的几页交班簿。

![Stillshore 余岸主菜单](docs/images/python-title.png)

## 绕岛看海

划到沉船旁，按一次 `E`。等第三次收绳，看看从船板缝里捞出了什么。

有了望远镜和航线线索，沿着海岸找个高处，按 `R` 举镜。几朵白浪总在同一个地方碎开。绕到岛的另一面再看，水下的礁石就露了出来。

按 `H` 看地势，按 `M` 翻海图。图上只记下你观测过的山头。等四面海岸都看过了，才会标出接船湾。

![第四次举镜，海面两排白浪之间露出水道](docs/images/python-lookout.png)

## 掌心的鱼

水面冒起一串小泡，刚才从指缝里溜走的鱼又游回来了。

岸边选「钓鱼」，或下水后按 `F` 徒手捞鱼。按住空格或鼠标左键让白线向右，松开向左。跟着金色区游，进度满了就会自动收竿或合掌。偏得越远、越久，进度退得越快。归零之前把白线追进金色区，还有机会。同一个鱼点的鱼有自己的游法，多看两次就能摸清它在哪里掉头。

![湖中捞鱼，白线紧跟鱼下方的金色区域](docs/images/python-lake.png)

## 雨落湖岸

夏天的浆果熟得快。到了冬天，溪水变浅，湖岸会多露出几块湿地。你可以把浆果丛移到帐篷旁边，也可以趁天还亮，下水捞两条鱼。

晴朗的夜里，水边能看见萤火虫。一下雨，篝火就照不到帐篷后面那几棵树了。要是打算走远，带一支松脂火把，或是去采月露花，做盏随身灯。

![雨夜的湖岸，篝火旁开着月露花](docs/images/python-rain.png)

## 开始旅程

**v0.2.0-python.25** · Windows x64 · 简体中文 · 单人 · 预览版

1. 下载并完整解压 [Windows 游戏包](https://github.com/Owful/stillshore/releases/download/v0.2.0-python.25/Stillshore-0.2.0-python.25-Windows-x64.zip)，打开 `Stillshore` 文件夹，双击 `Stillshore.exe`。
2. 选择「新的旅程」和上岸的季节。先找淡水，再去树下和海滩搜一搜。树枝和石头各一份就能做石斧。

旧旅程已经找到接船湾，救援信号还不到 95% 时，可以按 `R` 选择「重勘海岸」。暂停重勘就能回到原航线。

| 带上原来的进度 | 操作 |
| --- | --- |
| Python 版 | 退出旧版，备份并复制整个 `saves` 文件夹到新版 `Stillshore.exe` 旁。已有其他进度时，请先单独保留两份存档。 |
| Windows x64 中文 C++ 版 | 备份旧版 `bin/save.dat`，在新版主菜单选择「导入旧版存档」并打开该文件。 |
| 找回上一份存档 | 在主菜单选择「恢复备份」，按游戏天数、时间和岛屿编号辨认旅程。恢复前会自动备份当前进度。 |

## 沿溪而行

在潮线上捡到一只漂流瓶，里面的纸条提到了溪边的铃铛。顺着溪水往高处走，看看能不能找到《第三声铃响》里的三件遗物。

![溪边拾取小铜铃，背后是从山坡流入湖泊的溪水](docs/images/python-creek.png)

树上的藤蔓、枝头的果子和脚边的碎石，拿走多少，原地就少多少。还有剩的，随时可以回来接着搜。搜空了，才需要等一阵。

## 常用操作

| 想做的事 | 操作 |
| --- | --- |
| 行走与互动 | `WASD` / 方向键或单击地面移动，`E` 与选中的目标互动 |
| 拾取与捕捉 | 点击物品或按 `E` 拾取，按住 `Shift` 轻步，按 `F` 捕捉 |
| 切换目标 | 走近后看底栏，按 `Tab` 切换目标，鼠标移到灰色按钮上查看条件 |
| 游泳与打捞 | 选中湖面或海面，点「下水游泳」。沉船旁按 `E` 打捞，其他地方按 `E` 返岸 |
| 徒手捞鱼 | 水中按 `F` 或点鱼影，跟住金色区，满格自动合掌 |
| 钓鱼 | 空格或鼠标左键按住向右，松开向左，白线跟上金色区，满格自动收竿 |
| 摇树 | 枝头进入亮框时轻点空格，左右交替共三次 |
| 救援 | 按 `R` 查看航线、登高观测或向来船回信 |
| 移栽 | 做好木铲，在「行动」里点「移栽选株」。移树要先砍树、收木料，再挖树根 |
| 观察地势 | `H` 切换等高线，指向地块查看坡向 |
| 探索地图 | `M` 或点击小地图，点已探索的地块查看，空格回到人物 |
| 查看四周 | 右键拖动画面，滚轮缩放场景 |
| 建造、背包、制作 | `B`、`I`、`C`，滚轮翻看右侧清单 |
| 从水壶喝水、包扎 | `K`、`J` |
| 保存、暂停 | `F5`、`Esc` |

## 从源码运行

Python 3.12 与 pygame-ce 驱动游戏。进入 `python` 目录，运行以下命令即可从源码启动。

```powershell
python -m pip install -r requirements.txt
python run.py
```

[Python 版说明](python/README.md)里有存档、测试和 Windows 打包方法。

<details>
<summary>旧版 C++ 预览包、截图与资料</summary>

[下载 v0.1.0-preview.14](https://github.com/Owful/schiffbruch-zh/releases/tag/v0.1.0-preview.14) · [旧版游玩指南](docs/游玩指南.md) · [构建说明](IMPROVEMENTS.zh-CN.md) · [行动与制作对照](行动与制作对照.md)

旧版采用 C++17、CMake 和 SFML 2.6.2。下方图片记录旧版的地图与手记界面。

![余岸 Stillshore 的菱形岛屿总览](docs/images/isometric-map.png)

![依据实际行动生成的夜晚手记](docs/images/night-journal.png)

[旧版交互调整记录](docs/下一步交互调整.md)

</details>

## 来源与许可

中文改进版与 Python 移植主创为 **Owfulw 哦好风**。项目曾用名为「漂流之境 · 交互修正版」。[正式 Fork](https://github.com/Owful/stillshore) 与 [中文改进仓库](https://github.com/Owful/schiffbruch-zh) 同步发布。

原作由 **Dirk Plate** 创作，Windows C++ 移植由 **Lukas Dürrenberger（eXpl0it3r）** 开发，原仓库历史音乐署名为 **Heiko Plate**。[上游仓库](https://github.com/eXpl0it3r/Schiffbruch)与[原项目说明](README.upstream.md)保留原作者信息。

原项目采用 [CC BY 4.0](LICENSE)。本版沿用原作美术素材，改动了语言、交互、渲染和生存机制，并用 Python 重写游戏逻辑。音频来源与改动见[声音说明](AUDIO_CREDITS.md)。[Python 版第三方组件](python/THIRD_PARTY.md)和 [C++ 版第三方组件](THIRD_PARTY.md)适用各自许可。原作者与第三方库均未为本改进版背书。
