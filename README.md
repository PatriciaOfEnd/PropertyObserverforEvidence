# POE - Property Observer for Evidence

<img src="src/poe/poe.png" width="72" height="72" alt="POE">

POE 是 Windows 上的 macOS 文件扩展属性查看器。它通过 The Sleuth Kit（TSK）以只读方式打开磁盘镜像中的 APFS 卷。调查下载文件时，可以直接在原卷中查看哪个应用设置了隔离标记、文件来自哪个网址，以及 macOS 记录的下载时间。

## 快速开始

1. 在 64 位 Windows 上安装 64 位 Python 3.10–3.14。从本仓库的 **Code → Download ZIP** 下载源码并解压。
2. 双击 `start.cmd`。首次启动需要联网安装依赖，之后可以离线分析镜像。
3. 点击 **配置 TSK**。如果还没有 TSK，可在该窗口打开 **TSK 官方下载页**，下载并完整解压 Windows 版（例如 4.14.0）。点击 **浏览**，选择解压目录或其中的 `bin` 目录，再点 **验证并保存**。
4. 点击 **打开镜像**，选择包含 APFS 卷的原始磁盘镜像，或选择分段镜像的第一段（`.E01`）。在右上角选择卷，双击目录进入，单击文件查看扩展属性。加密卷需先解锁到 TSK 可读取的状态。

POE 会在当前 Windows 用户的本地应用数据目录中保存 TSK 位置、上次打开的镜像路径和卷内浏览位置，配置文件为 `POE/settings.ini`。

<details>
<summary>用 PowerShell 从源码安装和启动</summary>

在解压后的项目目录运行以下命令。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\poe.exe
```

</details>

## 查看下载文件的来源

在 macOS 数据卷中打开 `/Users/<用户名>/Downloads/`，选中要调查的文件。已知文件在卷内的完整路径时，可将路径粘贴到地址栏并按回车。只知道文件名时，输入名称可筛选当前目录，点击 **搜索子目录** 可一并查找下级目录，最多显示 500 个匹配项。

在右侧属性列表中选中一项，打开 **字段解读**。下载文件可能保留以下属性。

| 扩展属性 | 可以核对的信息 |
| --- | --- |
| `com.apple.quarantine` | 设置隔离标记的应用（agent）、标志位，以及属性中记录的时间和事件 UUID。时间同时显示为 UTC 和 UTC+08:00。 |
| `com.apple.metadata:kMDItemWhereFroms` | 文件记录的来源网址，可能有多个。 |
| `com.apple.metadata:kMDItemDownloadedDate` | 系统记录的下载时间，以 UTC 显示。 |

例如，调查一个 `.dmg` 安装包由哪个浏览器下载时，先查看 `com.apple.quarantine` 的 agent，再用来源网址和时间匹配该浏览器的下载记录。

## 复核与导出

用 **原始字节** 查看选中属性的十六进制预览，用 **istat 原文** 核对文件 inode、属性编号和字节数。**命令记录** 中可以查看 POE 实际执行的 TSK 命令、退出码和错误信息。

在 **导出** 菜单中按用途选择格式。

- **JSON** 保存当前文件的完整报告，包含镜像与卷信息、文件路径、inode、读取命令、字段解读，以及已读取属性的原始字节（Base64 编码）。
- **CSV** 将当前文件的属性按行列出，方便在表格中查看或比较。
- **所选属性的原始字节** 将单项属性完整保存为 `.bin`。自动读取上限为单项 1 MiB、每个文件合计 4 MiB。超过上限时可用此选项单独提取，POE 会核对导出长度与 `istat` 记录的字节数。

## 许可证

POE 采用 [MIT 许可证](LICENSE)。TSK 和 Qt for Python 的许可条款见[第三方说明](THIRD_PARTY.md)。
