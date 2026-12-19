# dgpu-boot-display

[English](README.md) | [中文说明](README.zh-CN.md)

**让混合输出笔记本的外接显示器在固件 POST 阶段和 GRUB 菜单阶段就有画面——不刷 BIOS。**

本项目适用于“内屏接核显、外接显示口接独显”的笔记本：通过修改 UEFI NVRAM 中的一个显示策略设置，让独显成为启动阶段的主显示。设置可回滚，提供离线校验工具和 UEFI Shell U 盘工具包生成器。

> **状态：单平台参考实现。** 参考验证平台为 **机械革命 X8 Pro**（MECHREVO X8 Pro）：第 11 代 Intel Tiger Lake-H + NVIDIA GA106M、混合输出；显示路由拓扑尚未完全定性。不同固件的变量名、偏移和可选值可能不同。
>
> 使用前请阅读 [DISCLAIMER.md](DISCLAIMER.md)、[PRIVACY.md](PRIVACY.md)、[docs/safety.md](docs/safety.md)。仓库不包含任何厂商固件、BIOS 镜像、VBIOS、Logo 或厂商代码。

## 要解决的问题

很多双显卡笔记本把内屏接在核显上，把 HDMI/DP/USB-C 等外接口接在独显上。混合模式下，固件启动阶段的 GOP 控制台可能只使用核显：

- 开机 Logo、BIOS 设置界面和 GRUB 阶段，外接屏没有信号。
- 进入操作系统、加载独显驱动之后，外接屏才亮。
- `prime-select nvidia` 或厂商控制面板只影响操作系统显示，无法改变操作系统加载前的固件行为。

## 这个项目做什么

在固件提供 **Primary Display** 设置的机器上，把主显示设备从混合模式（HG）改为 PEG（独显）：

| 设置 | 默认模式 | 外接屏模式 |
|---|---|---|
| Primary Display | HG（混合） | PEG Slot（独显） |
| Internal Graphics | Auto | Auto |
| 启动阶段控制台 | 核显 | 独显 |
| 开机时内屏 | 有画面 | 关闭 |
| 开机时外接屏 | 通常无信号 | 固件 Logo / GRUB |
| 进入系统后 | 由驱动决定 | 启动显示归独显；内屏保持关闭 |

方法使用平台自带 UEFI Shell 的 `dmpstore` 命令，把变量文件写回 NVRAM，然后回读校验。**不写固件区，不执行 BIOS 更新。**

一个 U 盘工具包可在“外接屏模式”和“默认模式”之间切换。设置在普通重启后保持；U 盘只在需要切换模式时使用。

## 这个项目不做什么

- 不刷写、不修改 BIOS/EC/ME 等固件区域。
- 不包含或再分发固件镜像、变量转储、IFR 文件、厂商工具。
- 不绕过 Secure Boot、固件写保护、授权或其他安全机制。
- 不保证 POST 阶段同时点亮两块屏。在参考固件上，可用的外接屏模式使用 `Internal Graphics = Auto`，固件层会关闭核显。
- 不保证所有混合输出机型通用；外接显示口必须接在独显上，且固件必须有可用的主显示设置。
- 不改变操作系统自己的关机动画或厂商启动画面。
- 已在 Linux/GRUB 场景下测试；Windows Boot Manager 尚未测试。

如果目标是开机自检阶段双屏同时显示，本方法可能不适用。参考平台上失败的组合记录在 [docs/findings.md](docs/findings.md)。

## 参考结果（机械革命 X8 Pro）

| 项目 | 值 |
|---|---|
| 笔记本 | 机械革命 X8 Pro（MECHREVO X8 Pro） |
| CPU / GPU | 第 11 代 Intel Tiger Lake-H + NVIDIA GA106M |
| 显示拓扑 | 混合输出；外接接口由独显驱动；内屏路由取决于固件显示模式 |
| Setup 变量 | `SaSetup` |
| 变量 GUID | `72C5E28C-7783-43A1-8767-FAD73FCCAFA4` |
| 数据大小 | `0x440` 字节 |
| Primary Display | HII `VarOffset 0xBA`，默认 `0x04`（HG） |
| Internal Graphics | HII `VarOffset 0xC0`，默认 `0x02`（Auto） |
| 外接屏模式 | `0xBA = 0x01`（PEG），`0xC0 = 0x02`（Auto） |
| 默认模式 | `0xBA = 0x04`（HG），`0xC0 = 0x02`（Auto） |

外接屏模式下的观察结果：

- 外接屏出现厂商 POST Logo 和 GRUB 菜单。
- 核显从操作系统的 PCI/DRM 列表中消失，内屏无信号。
- 下一次正常冷启动仍然使用外接屏，无需插入 U 盘。

失败的尝试：

- `Primary Display = PEG` 且 `Internal Graphics = Enabled` 不稳定：一次启动后固件把 Primary Display 写回了 HG。不要把它当作稳定的双屏 POST 方案。
- 把 `ConOut` / `ConOutDev` 改为独显路径优先后，参考平台开机阶段输出没有改变；重启后的持久性未在参考测试中定版，因此 ConOut 修改只能作诊断，不能作为持久启动模式。
- 在 UEFI 环境中，核显和独显的 GOP 句柄可能同时存在，但固件仍然只把核显作为启动控制台。GOP 存在不等于启动画面会出现在外接屏。

机型作为兼容性参考公开；固件版本、序列号、系统 UUID 和其他机器标识未包含。机型名称仅用于标识测试硬件，本项目与机械革命厂商无关。参考配置见 [examples/tigerlake-hybrid-reference/](examples/tigerlake-hybrid-reference/)。

## 前提条件

- 你自己的设备，并且你有权修改。
- 基于自己机器固件得到的 IFR 文本，用于确认变量名、GUID、偏移和取值。
- 一个可信的 EDK2 UEFI Shell（带内置 `dmpstore` 命令），放在 FAT32 U 盘上。本仓库不提供 UEFI Shell 或厂商启动文件。
- 从 UEFI Shell 导出的当前变量文件。
- 主机上 Python 3.9 或更新版本。
- 写入 NVRAM 时连接电源适配器。
- 可恢复路径：原始变量备份、写入/回读工具、另一个可启动设备。

## 快速开始

以下命令假设你已经有自己的 IFR 文本和可启动的 UEFI Shell。**不要照搬参考偏移，先核对自己的 IFR。**

### 1. 在 IFR 中定位字段

```bash
git clone https://github.com/xiasheng0/dgpu-boot-display.git
cd dgpu-boot-display

python3 tools/ifr_find.py setup.ifr.txt "Primary Display" "Internal Graphics"
```

核对输出中的变量名、GUID、HII `VarOffset`、字段宽度、选项值和数据区大小。

参考配置使用 `SaSetup`、GUID `72C5E28C-7783-43A1-8767-FAD73FCCAFA4`、数据大小 `0x440`、偏移 `0xBA` 和 `0xC0`。**这不是通用 ABI。**

### 2. 导出当前变量

在 UEFI Shell 中，当前卷为 U 盘根目录时执行：

```text
dmpstore -s SaSetup.bin -guid 72C5E28C-7783-43A1-8767-FAD73FCCAFA4 SaSetup
```

在测试过的 Shell 上，`-guid` 必须显式给出；省略 GUID 时，对非默认变量存储可能静默失败。保留这个未修改文件作为默认/出厂快照。

在主机上检查：

```bash
python3 tools/dmpstore.py inspect SaSetup.bin --peek 0xBA --peek 0xC0
```

工具会输出记录布局、CRC 状态和指定偏移处的当前字节。文件必须 CRC 有效；生成配置时要求只有一个变量记录。

### 3. 生成外接屏模式的变量文件

只有上述变量名、GUID、数据大小和 IFR 偏移都与你的机器一致时，才能直接使用参考配置；否则复制 JSON，替换成自己的值。

```bash
python3 tools/apply_profile.py \
  --input SaSetup.bin \
  --profiles examples/tigerlake-hybrid-reference/profiles.json \
  --mode external \
  --output external.bin
```

工具会：

1. 要求输入文件 CRC 正确；
2. 校验变量名、GUID、数据大小；
3. 校验每个字段当前的预期值；
4. 只修改列出的字段；
5. 重新计算 dmpstore CRC32；
6. 写盘前重新解析输出。

只要有一个当前值不匹配，工具就会停止，不写文件。这是有意设计，避免覆盖没有检查过的状态。参考 `external` 配置预期当前是默认状态（`0x04`/`0x02`）；如果已经处于其他状态，请重新导出并调整 `expect`。

### 4. 生成 U 盘工具包

```bash
python3 tools/make_usb_kit.py \
  --var SaSetup \
  --guid 72C5E28C-7783-43A1-8767-FAD73FCCAFA4 \
  --external external.bin \
  --default SaSetup.bin \
  --out usb-kit
```

把 `usb-kit/` **里面的文件**复制到已有 UEFI Shell 的 FAT32 U 盘根目录，不要放进子目录。工具包默认的 `startup.nsh` 是只读脚本：只导出当前变量到 `current.bin`。

要让 U 盘执行外接屏模式写入，在 U 盘根目录把 `apply-external.nsh` 覆盖到 `startup.nsh`，例如：

```bash
cp apply-external.nsh startup.nsh
sync
```

然后关机，通过固件启动菜单选择 U 盘启动，等待：

```text
Done. Readback: verify-external.bin.
Power off, remove the USB, then cold-boot normally.
```

关机、拔掉 U 盘，再正常冷启动。外接屏此时应显示 POST Logo 和 GRUB。要核对 UEFI Shell 的回读结果，可在进入系统后重新插上 U 盘，比较 `verify-external.bin` 与 `mode-external.bin`：

```bash
sha256sum mode-external.bin verify-external.bin
```

如果 `startup.nsh` 仍然是 `apply-external.nsh`，不要为了检查而再次从 U 盘启动；先把 `startup.nsh` 换回 `status.nsh`。

### 5. 切换回来

使用包含 `--default` 的 U 盘工具包，把 `apply-default.nsh` 设为 `startup.nsh`；或者用只读快照 `current.bin` 配合 `restore-current.nsh` 恢复。每次切换模式都需要多一次从 U 盘启动来写变量，然后再正常冷启动。设置本身会在普通重启后保持。

切换完成后，把 `startup.nsh` 换回 `status.nsh`，让下一次 U 盘启动默认只读。

## 为什么不能只改 GRUB 或系统显示设置？

`GRUB_GFXMODE`、`prime-select` 和 NVIDIA 控制面板都在固件选定启动显示之后才生效。如果固件没有初始化独显的 GOP 控制台，GRUB 无法让没有信号的接口亮起来。本项目修改的是固件在初始化控制台**之前**读取的变量，所以在参考平台上，厂商 Logo 和 GRUB 都移到了外接屏。

## 为什么不改 `ConOut`？

`ConOut`/`ConOutDev` 是 UEFI 控制台变量，不是主显示策略。参考测试中，把控制台顺序改为独显路径优先后，下一次冷启动的开机阶段输出没有改变；重启后的持久性未定版。它只能作诊断，不适合作为长期启动模式开关。

## 安全与恢复

请阅读 [docs/safety.md](docs/safety.md)，并保留原始变量文件。写入前确认：

- 回读流程在目标 Shell 上可用；
- 即使内屏黑屏，也能通过外接屏或盲操作启动 U 盘；
- 连接电源适配器；
- 一次只改一个变量，并观察一次完整冷启动。

如果显示配置异常，从 U 盘恢复原始变量或快照；必要时在 BIOS Setup 中加载默认设置或清 CMOS。不要一开始就刷 BIOS。

## 隐私

本项目是静态、离线工具：

- 没有遥测、分析、网络请求或账户系统；
- 仓库不包含序列号、系统 UUID、MAC 地址、主机名、本机用户名或个人路径；
- 不包含 BIOS/IFR/NVRAM 转储；
- 测试机型（机械革命 X8 Pro）和维护者的 GitHub 昵称已按维护者意愿公开；固件版本和机器标识未包含。

[PRIVACY.md](PRIVACY.md) 给出了分享日志或 Issue 前的检查清单。GitHub 平台本身会按其规则处理仓库和 Issue 数据。

## 参与贡献

欢迎提供脱敏的平台报告、修正后的配置文件和工具改进。**不要上传固件镜像、IFR 文本、变量转储，或包含机器标识的日志。** 请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 维护者

参考测试和本仓库由 [@xiasheng0](https://github.com/xiasheng0) 维护。

## 仓库结构

```text
docs/                         方法、安全说明、脱敏后的参考结果
examples/                     测试机型的脱敏参考配置
tools/dmpstore.py             读取/检查/修改 dmpstore 变量文件
tools/apply_profile.py        应用并校验命名模式
tools/ifr_find.py             在文本 IFR 中搜索设置字段
tools/make_usb_kit.py         生成 UEFI Shell U 盘工具包
tests/                        离线单元测试（不需要固件）
.github/workflows/tests.yml   CI：单元测试与二进制文件检查
```

## 测试

```bash
python3 -m unittest discover -s tests -v
```

测试使用合成的变量记录，不需要访问固件；同时会检查仓库中是否出现常见固件二进制格式或明显的个人信息。

## 相关工作

下面这些项目可作为工具、证据组织方式或相邻固件工作的参考。它们不是本仓库的依赖，也不被表述为“外接屏 POST 显示”这一同题问题的现成解法。

| 项目 | 可参考什么 | 边界 |
|---|---|---|
| [LongSoft/UEFITool](https://github.com/LongSoft/UEFITool) | 查看 UEFI 固件镜像，并从自己的备份中提取 Setup 模块 | 固件查看工具；不决定开机显示策略 |
| [LongSoft/IFRExtractor-RS](https://github.com/LongSoft/IFRExtractor-RS) | 把 UEFI IFR 数据转成可读文本，用于定位 Primary Display 等字段 | 只做提取；偏移仍须在目标固件上确认 |
| [datasone/setup_var.efi](https://github.com/datasone/setup_var.efi) | UEFI Shell 下读写变量的工具，与 `dmpstore` 工作流相邻 | 通用变量工具；本项目使用带校验的 profile 与回读检查 |
| [ElDavoo/tongfang-gm7mg7p-re](https://github.com/ElDavoo/tongfang-gm7mg7p-re) | 同方 GM7MG7P 同板逆向记录与证据组织方式 | 侧重 EC/Control Center；不是外接屏开机显示解法 |
| [NicoPi-dev/msi-gp76-bios-hidden-options](https://github.com/NicoPi-dev/msi-gp76-bios-hidden-options) | 用 IFR 数据映射 AMI Aptio V 隐藏 Setup 选项的完整例子 | 厂商与目标不同；适合参考文档组织方式 |
| [joaovcolussi/samsung-galaxy-book2-bios-unlock-undervolt](https://github.com/joaovcolussi/samsung-galaxy-book2-bios-unlock-undervolt) | 不刷机、用 `setup_var` 分阶段改 NVRAM 并记录结果的工作流 | 机器与目标不同；适合参考安全与结果报告方式 |
| [acidanthera/OpenCorePkg](https://github.com/acidanthera/OpenCorePkg) | 引导器侧 GOP 控制台背景，包括 `ProvideConsoleGop` | 引导器路线；本项目改的是固件 Setup 策略 |

## 许可证

MIT，详见 [LICENSE](LICENSE)。本项目是独立的互操作性研究项目，与任何笔记本、GPU 或固件厂商无关，也未获得其认可或支持。详见 [DISCLAIMER.md](DISCLAIMER.md)。
