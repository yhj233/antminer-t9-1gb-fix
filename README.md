# AntMiner T9 (Zynq XC7Z010) 控制板 1GB DDR 内存修复

把 [opensatellite/antminer_t9](https://github.com/opensatellite/antminer_t9) 的 PYNQ 启动文件从
**512MB 配置** 修正为 **1GB 配置**，解决板子识别不到 1GB 内存以及启动过程中随机内核
Oops / panic 的问题。

## 适用硬件

| 项目 | 值 |
|---|---|
| 控制板 | AntMiner T9 控制板（XC7Z010-1CLG400C，丝印 V1.2 等） |
| DDR 颗粒 | 2 × Micron **MT41K256M16LY-107**（FBGA 丝印 **D9SDD**），4Gb ×16，DDR3L-1866，15 位行地址，2 颗组成 32bit = **1GB** |
| NAND | MT29F2G08ABAEAWP 256MiB（**不需要改 NAND**） |

> ⚠️ 只适用于 1GB（D9SDD / MT41K256M16）的板子。512MB 版本（D9PTK /
> MT41K128M16JT-125）使用原版启动文件即可，**不要**打这个补丁。

## 问题现象

原版 PYNQ 启动文件按 512MB 板（`MT41K128M16JT-125`，2Gb ×16，14 位行地址）生成：

- 内核只看到 512MB（`Memory: 491036K/524288K available`）；
- 启动到 systemd 阶段时随机出现内核 Oops，例如
  `load_module` 空指针、`do_epoll_ctl` 访问非法地址、epoll 链表损坏，
  随后 `Kernel panic - not syncing: Attempted to kill init!` 卡死；
- 有时能正常启动，但运行一段时间后 "自己死掉"（串口无响应，复位后又随机崩溃）。

原因不是单一内核 bug：**FSBL 把 4Gb 颗粒当成 2Gb 颗粒初始化**——DDRC 地址映射只开了
14 位行地址（只访问 512MB），并且 tRFC/时序、PHY 训练参数全按 2Gb 芯片计算，刷新不足 +
链路裕量过低 → DDR 随机位翻转 → 内核内存损坏。

仅把设备树里的 `memory` 改成 1GB 是**错误**的：高 512MB 会别名回卷到低 512MB，必然损坏
内存。必须同时改 **FSBL 的 DDRC 初始化表** 和 **DTB 的 memory 大小**。

## 修复原理

从板载 NAND 只读提取原厂 2018 年 FSBL，对比其中 `ps7_ddr_init_data_3_0` 寄存器表，
找到 **22 个 DDRC 寄存器差异**，把 PYNQ FSBL 里的对应表项值替换成原厂（1GB 配置）值：

| 关键差异 | 512MB（原版 PYNQ） | 1GB（原厂） | 含义 |
|---|---|---|---|
| DDRC `0xF8006044` | `0x0FF66666` | `0x0F666666` | 地址映射：row_b14 由 `0xF`(禁用) 改为 `0x6`(启用第 15 位行地址) |
| DDRC `0xF8006004` | `0x00001082` | `0x00001081` | 刷新时序（tRFC 等） |
| DDRC `0xF8006014` | `0x0004159B` | `0x0004281A` | DRAM 时序 |
| DDRC `0xF8006018` | `0x44E458D3` | `0x44E458D2` | DRAM 时序 |
| DDRC `0xF800601C` | `0x7282BCE5` | `0x720238E5` | DRAM 时序 |
| DDRC `0xF8006030` | `0x00040B30` | `0x00040930` | DRAM 时序 |
| `0xF800612C` ~ `0xF8006188` | … | … | 共 16 个 PHY 配置/训练参数 |

完整 22 项对照表（含 BOOT.BIN 内精确偏移）见
[docs/DDR_REGISTERS.md](docs/DDR_REGISTERS.md)。

修改内容（只改 SD 卡启动分区文件）：

1. **`BOOT.BIN`**：修改 PYNQ FSBL `ps7_ddr_init_data_3_0` 表 22 个 `val` 字
   （文件偏移 `0x12FF0`~`0x133D3`，实际仅 30 字节变化；Boot Header / Partition Header
   校验和仍然有效，文件大小不变）。
   - 原始 SHA256：`07973be29ff12c2a09bee6a29f544f82f1f25ec1049817ee976ca24ef44a3307`
   - 修复 SHA256：`a89d903a255d18fcf8c0af2fccf65658649624e4226137feb637006181c23952`
2. **`system.dtb`**：`/memory@0` 的 `reg` size 从 `0x20000000` 改为 `0x40000000`
   （文件偏移 `0x2AA4`，1 字节 `0x20 → 0x40`）。
   - 原始 SHA256：`e7abe802962101948fff0db61bc31021ad191a27321a726db2c234a54fce1592`
   - 修复 SHA256：`ab87fc3866e77f1a696263b855da109bb316b8374966a07bd293f5942760e4a3`
3. 源码里的两份 DTS（`petalinux-dts/zynq-antminer-t9.dts`、`u-boot-dts/zynq-antminer-t9.dts`）
   的 `memory@0` 同步改为 `0x40000000`，补丁在 [dts/](dts/)，
   这样以后重编 U-Boot 就不会再打印 `DRAM: ECC disabled 512 MiB`。

NAND **全程只读**，没有写入或擦除，原厂固件保持不变。

## 使用方法

### 方式 A：直接使用修复好的文件（推荐）

SD 卡上的启动分区（第一分区，FAT）里有原来的 `BOOT.BIN` 和 `system.dtb`：

```bash
# 在板子上（SSH 或串口）
cd /boot
cp -a BOOT.BIN BOOT.BIN.orig
cp -a system.dtb system.dtb.orig
# 把 prebuilt/BOOT.BIN 和 prebuilt/system.dtb 拷到 /boot 覆盖，或直接把 SD 卡插到电脑上替换
sync && reboot
```

在 PC 上操作 SD 卡时，把 SD 卡第一个分区挂载后直接用 `prebuilt/` 里的两个文件覆盖即可
（建议同样保留 `.orig` 备份）。本仓库的 `prebuilt/` 文件就是本板验证通过的成品，
SHA256 应与上面列出的一致。

### 方式 B：对原版启动文件打补丁

先准备好原版（未修改的）`BOOT.BIN` 和 `system.dtb`（来自
[opensatellite/antminer_t9](https://github.com/opensatellite/antminer_t9) 的 `boot/` 目录），然后：

```bash
python3 apply_patch.py <orig_dir> <out_dir>
python3 apply_patch.py --verify <out_dir>
```

脚本只用标准库，会校验输入 SHA256、逐字检查旧值、输出与上面一致的修复文件。
`--verify` 可以判断某个目录里是原版还是修复版。

把 `<out_dir>` 里的两个文件覆盖到 SD 启动分区并重启：

```bash
cp /boot/BOOT.BIN.orig /boot/BOOT.BIN      # 若已有备份
cp /boot/system.dtb.orig /boot/system.dtb
# 用 out_dir 下的文件覆盖 /boot/BOOT.BIN 和 /boot/system.dtb
sync && reboot
```

### 验证

重启后：

```bash
cat /proc/meminfo | head -1        # MemTotal: 1028284 kB 左右（约 1004 MB）
dmesg | grep -E "Memory:|HighMem"  # Memory: 1010876K/1048576K available
                                   # HighMem [mem 0x30000000-0x3fffffff]
```

本板实测：

- `Memory: 1010876K/1048576K available`，`MemTotal: 1028284 kB`；
- Zone：Normal `0x0–0x2FFFFFFF`，HighMem `0x30000000–0x3FFFFFFF`；
- 用户态 `mmap` 分配 850MB 并填充/逐块校验：`verify OK`（11.3s），无 Oops/panic；
- 正常启动进入 PYNQ Linux（3.0 image / pynq 3.1.1，Ubuntu 22.04），
  `journalctl -b -p err` 无错误。

更多实测信息（外设、时钟、启动文件哈希、NAND 信息）见
[docs/board-inventory.md](docs/board-inventory.md)。

## 回滚

```bash
cp /boot/BOOT.BIN.orig /boot/BOOT.BIN
cp /boot/system.dtb.orig /boot/system.dtb
sync && reboot
```

如果已经无法启动：把 SD 卡拔出接到 PC，将 `BOOT.BIN.orig`、`system.dtb.orig`
改名覆盖回 `BOOT.BIN`、`system.dtb` 即可。

## 注意事项 / 已知限制

- **只能用于 1GB 板**（D9SDD / MT41K256M16LY-107 等 4Gb ×16 颗粒，15 位行地址）。
  插到 512MB 板上会因为地址位/时序不匹配而无法正常工作。
- U-Boot 仍会打印 `DRAM: ECC disabled 512 MiB`：那是 U-Boot 自带 control DT 里写死的
  显示值，不影响传给内核的 `system.dtb`；源码 DTS 已同步修改，重编 U-Boot 后即消失。
- 如果以后重新生成 FSBL（Vivado / PetaLinux），需要把 PS7 DDR 配置改成 4Gb ×16 对应型号
  （`MT41K256M16`，32bit）重新生成，或者对新的 FSBL 重新做本表的替换。
- 原版启动文件来自 PYNQ 官方镜像与 opensatellite/antminer_t9；`prebuilt/` 仅是对其
  30 字节（BOOT.BIN）+ 1 字节（system.dtb）的修补副本，版权归原作者。
- NAND 没有改动；用到的原厂 FSBL 仅通过 `/dev/mtd0` 只读读取，用于提取 DDR 初始化表。

## 仓库内容

```
.
├── README.md
├── apply_patch.py              # 对原版 BOOT.BIN / system.dtb 打补丁（Python 3，仅标准库）
├── prebuilt/
│   ├── BOOT.BIN                # 修复后的启动镜像（1GB 配置 FSBL + U-Boot）
│   └── system.dtb              # /memory@0 = 1GB 的设备树
├── dts/
│   ├── petalinux-dts.patch     # kernel dts memory 改 1GB
│   └── u-boot-dts.patch        # u-boot dts memory 改 1GB
└── docs/
    ├── DDR_REGISTERS.md        # 22 个 DDRC 寄存器逐项对照 + 原理
    └── board-inventory.md      # 实测硬件/软件信息
```

## 致谢

- [opensatellite/antminer_t9](https://github.com/opensatellite/antminer_t9)：AntMiner T9 的 PYNQ
  Linux 移植（启动文件、设备树、资料）。
