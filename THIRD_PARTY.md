# 第三方软件

MacViewer 自身的代码、图标和文档采用 [MIT 许可证](LICENSE)。本项目按 Python 源码和 wheel 发布。

## The Sleuth Kit

MacViewer 通过子进程运行用户安装的 `mmls`、`pstat`、`fls`、`istat` 和 `icat`。用户可在应用内打开官方下载页并配置本地目录。[TSK 下载](https://www.sleuthkit.org/sleuthkit/download.php)

TSK 核心涉及 IPL 和 CPL，其他组件各有条款。官方 Windows 压缩包还包含 Microsoft Visual C++ 运行库。微软对这些运行库的再分发主体及条件另有规定。仓库和 MacViewer 的源码包、wheel 均不分发该压缩包或其中的 EXE、DLL。[TSK 许可证说明](https://www.sleuthkit.org/sleuthkit/licenses.php) · [4.14.0 组件声明](https://github.com/sleuthkit/sleuthkit/blob/sleuthkit-4.14.0/licenses/README.md) · [Microsoft 再分发说明](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170)

## Qt for Python

MacViewer 使用 PySide6-Essentials 的 QtCore、QtGui、QtWidgets。安装时由 pip 获取 PySide6-Essentials 及其依赖，各组件的许可和声明以对应发行包为准。[Qt for Python 许可说明](https://doc.qt.io/qtforpython-6/licenses.html) · [PySide6-Essentials](https://pypi.org/project/PySide6-Essentials/6.11.1/)
