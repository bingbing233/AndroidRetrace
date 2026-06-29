# AndroidRetrace

基于 PySide6 + pyahocorasick 的桌面日志反混淆工具，用于把 Android 混淆日志按一个或多个 mapping 文件自动还原为可读日志。

## 功能

- 导入一个或多个 mapping 文件，例如 `class-mapping.txt`、`mapping.txt`、`dir-mapping.txt`
- 自动识别分隔符：Tab、`=`、`:`
- 忽略空行和非法行
- 使用 `pyahocorasick` 构建 Aho-Corasick 自动机
- 每个 mapping 文件单独构建一次自动机，避免重复构建大 mapping
- 支持按加载顺序组成 mapping pipeline，多阶段处理日志
- 支持可选启用 `mapping.txt` 的 R8/ProGuard stack trace 结构化解析
- 支持重置 mapping 加载状态后重新加载
- 支持导入 `log.txt` 或直接粘贴多行日志
- 支持重叠匹配，并按最长匹配优先替换
- 替换后保留原日志中未命中部分的空格、缩进、Tab 和换行
- 显示 mapping 条数、构建耗时、处理耗时、命中次数
- 支持复制结果和导出 txt
- 使用 `QThread` 执行 mapping 构建与日志处理，避免 UI 卡死

## 项目结构

```text
AndroidRetrace/
├── main.py
├── ui/
│   └── main_window.py
├── core/
│   ├── loader.py
│   ├── automaton.py
│   └── processor.py
├── worker/
│   └── worker.py
├── utils/
│   └── stats.py
├── scripts/
│   ├── build_macos.sh
│   └── build_windows.ps1
├── AndroidRetrace.spec
├── requirements.txt
├── requirements-build.txt
└── README.md
```

## 环境要求

- Python 3.10+
- PySide6
- pyahocorasick

安装依赖：

```bash
pip install -r requirements.txt
```

注意：`pyahocorasick` 的包名是 `pyahocorasick`，代码中的 import 名称是 `ahocorasick`。

## 运行

在项目目录执行：

```bash
cd AndroidRetrace
python main.py
```

## 打包分发

本项目使用 PyInstaller 打包。

重要限制：

- macOS 上打出的包用于 macOS。
- Windows 上打出的包用于 Windows。
- 不建议在 macOS 上直接交叉打 Windows `.exe`，PyInstaller 官方实践也是各平台分别构建。
- Apple Silicon Mac 打出的 `.app` 通常适用于 Apple Silicon Mac；Intel Mac 需要在 Intel Mac 或 Universal Python 环境中单独打包。

### macOS 打包

建议使用 Python 3.10+ 虚拟环境：

```bash
cd AndroidRetrace
python -m pip install -r requirements-build.txt
chmod +x scripts/build_macos.sh
scripts/build_macos.sh
```

产物：

```text
dist/AndroidRetrace.app
dist/AndroidRetrace-macos.dmg
dist/AndroidRetrace-macos.zip
```

优先把 `.dmg` 发给其它 Mac 用户；如果当前环境无法创建 `.dmg`，脚本会自动生成 `.zip`，解压后运行 `.app` 即可。首次打开如果被系统拦截，可在 Finder 中右键应用选择“打开”，或到“系统设置 -> 隐私与安全性”中允许打开。

### Windows 打包

在 Windows 电脑上安装 Python 3.10+ 后，在 PowerShell 中执行：

```powershell
cd AndroidRetrace
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-build.txt
.\scripts\build_windows.ps1
```

产物：

```text
dist\AndroidRetrace\AndroidRetrace.exe
dist\AndroidRetrace-windows.zip
```

把 `dist\AndroidRetrace-windows.zip` 发给 Windows 用户，解压后运行 `AndroidRetrace.exe`。

## mapping 格式

支持以下格式，程序会自动识别每行分隔符：

```text
a.b.C	com.example.RealClass
a.b.C = com.example.RealClass
a.b.C : com.example.RealClass
```

空行、缺少分隔符、key 或 value 为空的行会被忽略。

如果同一个混淆 key 出现多次，后出现的 value 会覆盖前面的 value。

`class-mapping.txt`、`dir-mapping.txt`、`class-mapping`、`dir-mapping` 会使用专用解析策略：

```text
real_name -> obfuscated_name
```

程序会自动反转为：

```text
obfuscated_name -> real_name
```

用于把日志里的混淆包名或类名还原回真实名称。

未勾选 `R8 mapping` 时，`mapping.txt` 会使用 R8/ProGuard 安全解析策略：

- 只解析类映射行：`real.class.Name -> obfuscated.class.Name:`
- 忽略方法映射行，例如 `1:4:void xxx():17:17 -> a`
- 忽略无包名的短混淆类名，例如 `a`、`bj`
- 忽略 `real == obfuscated` 的自映射

这样可以避免把日志里的行号、源码行号、普通字母误替换成 mapping 内容。完整的方法级 retrace 需要结构化解析 stack trace，不能用全文替换完成。

勾选 `R8 mapping` 时，程序会额外解析 `mapping.txt` 中的方法映射，并只对 stack trace frame 做结构化还原：

```text
obfuscated.Class.a(SourceFile:15)
```

会尝试还原为：

```text
real.Class.originalMethod(SourceFile:78)
```

R8 解析不会全文替换方法名，因此不会把普通文本里的 `a`、`b`、数字行号误替换。

## 使用方式

1. 点击 `Load Mapping` 选择一个或多个 mapping 文件。
2. 确认 `Mapping Pipeline` 中的顺序。程序会按列表顺序依次处理日志。
3. 点击 `Load Log` 导入日志，或直接把日志粘贴到左侧输入框。
4. 点击 `Run` 执行反混淆。
5. 在右侧查看结果。
6. 点击 `Copy Result` 复制结果，或点击 `Export Result` 保存为 txt。
7. 如需重新加载 mapping，点击 `Reset Mapping` 清空当前 pipeline。

如果需要以下处理链路：

```text
原始日志 -> class-mapping.txt -> 产物1 -> mapping.txt -> 产物2 -> dir-mapping.txt -> 最终结果
```

请按这个顺序加载：

```text
class-mapping.txt
mapping.txt
dir-mapping.txt
```

## 替换规则

程序会先用 Aho-Corasick 扫描出全部命中，再解决重叠冲突：

- 重叠命中优先选择最长匹配。
- 长度相同则选择更靠前的匹配。
- 已选择区间会阻止其它与它重叠的匹配，避免错误覆盖。
- 替换只改变命中的混淆字符串，未命中的原文格式会按原样拼接回结果。

例如：

```text
mapping:
ab = X
bcd = Y

log:
abcd

result:
aY
```

因为 `bcd` 比 `ab` 更长，所以冲突时选择 `bcd`。
