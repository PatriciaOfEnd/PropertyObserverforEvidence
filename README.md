# POE - Property Observer for Evidence

<img src="src/poe/poe.png" width="72" height="72" alt="POE">

在 Windows 上浏览磁盘镜像中的 APFS 卷，读取文件的 macOS 扩展属性。选中一个文件即可查看 `com.apple.quarantine` 的原文、设置属性的应用、时间和事件 UUID，也能查看下载来源网址和下载时间。POE 只读调用 The Sleuth Kit（TSK）。

## 快速开始

1. 准备 64 位 Windows 和 64 位 Python 3.10–3.14。下载本仓库的源代码并解压。
2. 双击 **start.cmd**。首次启动会在项目目录创建 `.venv` 并通过 pip 安装图形界面依赖，需要联网。安装完成后即可离线使用。
3. 点击 **配置 TSK**。已有 TSK 时，点 **浏览** 选择本机解压目录或它的 `bin` 子目录，再点 **验证并保存**。尚未安装时，点同一窗口的 **TSK 官方下载页**，下载并完整解压 Windows 发行包。已验证版本为 **4.14.0**。
4. 点击 **打开镜像**，选择 E01 的第一段或含 APFS 的原始磁盘镜像。切换到所需卷，在左侧双击目录、单击文件，右侧即显示该文件的属性。

启动器也可以从带有空格或中文的目录运行。TSK 位置和上次浏览位置按 Windows 用户保存在本机应用数据目录 `POE/settings.ini`。全新安装从空白界面开始。

## 查看与导出

- **定位文件**：在地址栏粘贴镜像中的完整路径。输入文件名可筛选当前目录，「搜索子目录」可递归查找，支持取消，最多显示 500 个匹配。
- **隔离属性**：展示 agent、标志位、UTC 时间、UTC+08:00 时间和事件 UUID。agent 记录设置隔离属性的应用。判断具体下载或编辑行为时可结合来源网址及相应应用的活动记录。
- **来源与时间**：解析 `com.apple.metadata:kMDItemWhereFroms` 和 `com.apple.metadata:kMDItemDownloadedDate` 的 plist。其他属性按格式显示 plist、UTF-8 文本或十六进制。
- **复核**：「istat 原文」可核对文件 inode、属性编号与字节数。「命令记录」显示实际调用、退出码和错误信息。TSK 对卷列表返回部分结果时，界面会标注。
- **导出**：JSON 包含镜像路径、卷、inode、读取命令、解读和已读取属性的原始 Base64。另可导出 CSV 或指定属性的完整字节。

单属性自动预览上限为 1 MiB，每个文件累计 4 MiB。超出预览范围的属性可单独导出，按 `istat` 声明的长度校验。当前支持 TSK 可直接读取的 APFS 卷，未提供加密卷解锁。

## 使用 wheel 或从源码安装

在项目目录运行以下 PowerShell 命令，即可安装到虚拟环境并启动。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\poe.exe
```

如果已下载本项目的 wheel，将上面的 `pip install .` 换成 `pip install 路径\poe_evidence-0.1.0-py3-none-any.whl`。也可在同一环境中用 `python -m poe` 启动。

## 开发与打包

在已准备的虚拟环境中执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -e . build
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m build
```

`dist/` 下的 wheel 与源码包可作为 GitHub Release 附件。测试使用临时目录与合成数据，无需证据镜像。项目代码采用 MIT 许可证；外部 TSK、Qt for Python 的条款见[第三方说明](THIRD_PARTY.md)。
