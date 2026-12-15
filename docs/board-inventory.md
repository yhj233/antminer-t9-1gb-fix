# 板子实测信息（修复后，SSH 192.168.2.135）

采集时间：2026-12-15，修复 1GB 内存并重启之后。

## 硬件（原理图 + 实板 + sysfs）

| 项目 | 实测 / 确认 |
|---|---|
| SoC | Xilinx Zynq-7000 `XC7Z010-1CLG400C`（silicon rev 0003），双核 Cortex-A9 |
| CPU | 2 × ARMv7 Cortex-A9 (part 0xc09 rev 0)，ARM 666 MHz，L2C-310 512 KB |
| DDR | 2 × Micron **MT41K256M16LY-107**（丝印 `D9SDD`，4Gb ×16，DDR3L-1866），32bit 无 ECC → **1 GB**；实际运行 DDR 533 MHz |
| NAND | Micron **MT29F2G08ABAEAWP**（ID `0x2c 0xda`），256 MiB SLC，页 2048B + OOB 64B，擦除块 128 KiB，2048 块，坏块表在 page 131008 / 130944；控制器 `pl35x-nand` @ `0xe1000000` |
| SD | 7.42 GiB SDHC；`mmcblk0p1` 130 MB FAT（`/boot`），`mmcblk0p2` 7.3 GB ext4（`/`） |
| 网络 | Cadence GEM（macb）@ `0xe000b000`，PHY Broadcom B50612D（PHYAD 1，Generic PHY 驱动），RGMII-ID，1 Gbps 全双工；MAC `a6:47:09:8e:8a:0b`；IPv4 `192.168.2.135/24`（DHCP），有全局 IPv6 |
| 串口 | Cadence UART `ttyPS0` @ `0xe0001000`，115200 8N1 console；板载焊盘 J12（MIO48/49，3.3V） |
| FPGA | `fpga_manager fpga0` 已注册，状态 `unknown`，**PL 未加载 bitstream**（无 `/dev/uio*`、无 xdevcfg 节点）；`/sys/class/fpga_region/region0` 存在，等 PYNQ overlay 加载 |
| GPIO | `gpiochip512`（PS GPIO），无 PL GPIO chip |
| LED | 只有 `mmc0::`（SD 活动指示）；PL LED5~8 未在 dts 中定义 |
| I2C / SPI | 设备树未启用，`/sys/bus/i2c/devices`、`/sys/bus/spi/devices` 为空 |
| 供电 / XADC | VCCINT 1073 mV，VCCAUX 1920 mV，VCCBRAM 1075 mV，VCCPINT 1072 mV，VCCPAUX 1913 mV，VCCO_DDR 1592 mV（均正常）。XADC 芯片温度裸值 `in_temp0_raw≈2890`（按驱动 scale≈0.123 °C/LSB 折算约 82 °C，板子无散热片，建议留意温度） |

## 软件

| 项目 | 值 |
|---|---|
| 系统 | PynqLinux 3.0 (Carlisle)，基于 Ubuntu 22.04 (jammy)；hostname `pynq`；用户 `xilinx/xilinx` |
| 内核 | `Linux 6.6.0-xilinx-ge475cc1c9432 #2 SMP PREEMPT Thu Oct 24 20:07:19 +08 2024 armv7l`（GCC 11.2.0） |
| PYNQ | pip 包 **3.1.1**（`/home/xilinx/pynq`，git 安装）；Jupyter notebooks 在 `/home/xilinx/jupyter_notebooks` |
| 主要 Python 包 | numpy 1.21.5、pandas 1.3.5、scipy 1.8.0、matplotlib 3.5.1、Pillow 9.0.1 等 |
| 启动 | U-Boot 2024.01-dirty（2024-10-24）；`boot.scr` 加载 `uImage`→`0x3000000`、`system.dtb`→`0x2A00000`；无 ramdisk |
| 内核 cmdline | `root=/dev/mmcblk0p2 rw earlycon rootwait devtmpfs.mount=1 uio_pdrv_genirq.of_id="generic-uio" clk_ignore_unused` |
| 内存 | `MemTotal 1028284 kB`（≈1004 MB），`Memory: 1010876K/1048576K available`；Zone Normal `0x0–0x2FFFFFFF`、HighMem `0x30000000–0x3FFFFFFF`；CMA 预留 16 MB @ `0x3f000000`；512 MB swap（`/var/swap`） |
| 根文件系统 | 7.0G 用了 6.0G（91%），`/boot` 130M 用了 8.5M |
| 启动文件 SHA256 | 见下表 |
| 未启动成功的 systemd 单元 | `bootpy.service`、`clear_pl_statefile.service`、`haveged.service`（内核未启用 namespace）、`isc-dhcp-server(6).service`；均为 PYNQ 镜像固有、不影响使用 |
| 内核错误 | `journalctl -b -p err` 为空；无 Oops/BUG/panic |

### `/boot` 文件 SHA256

| 文件 | SHA256 |
|---|---|
| `BOOT.BIN`（已修复） | `a89d903a255d18fcf8c0af2fccf65658649624e4226137feb637006181c23952` |
| `BOOT.BIN.orig`（原始） | `07973be29ff12c2a09bee6a29f544f82f1f25ec1049817ee976ca24ef44a3307` |
| `system.dtb`（已修复） | `ab87fc3866e77f1a696263b855da109bb316b8374966a07bd293f5942760e4a3` |
| `system.dtb.orig`（原始） | `e7abe802962101948fff0db61bc31021ad191a27321a726db2c234a54fce1592` |
| `uImage` | `ff538c847b49a1e67ddbd7b283a8a6cd239815fb3a05aeb0e833cd4898cf8ed8` |
| `boot.scr` | `764c111e2c141af8bb639de3c07338ff855bb49ca26fdc01190b1b893638c017` |
| `u-boot.elf` | `d007775629186e46b6989f58d74d661f498e7393a3901727e96543012d120397` |
| `pynq_t9_fsbl.elf` | `32ff3c9492e2f89160cec0c87c856a33feb3edf40c911f2381bbfa26bc6a0715` |

## NAND

- MTD 设备只有一个：`mtd0: 0x10000000 0x00020000 "pl35x-nand-controller"`（整片 256 MB，无分区表），
  设备节点 `/dev/mtd0`（读写）、`/dev/mtd0ro`（只读）、`/dev/mtdblock0`。
- 原厂固件仍在 NAND 中，全程只读、未擦未写。以下镜像保存在工作目录 `t9/board_info/`（体积较大，未放进本仓库）。
- 镜像中可见的原厂结构（近似）：`0x0` FSBL（2018-03-29）、`0x1D770` U-Boot 2014.01（字符串在 `0x2616CB`，`U-Boot 2014.01-gfb1d3e7-dirty (Mar 09 2018)`）、`0x1100000` uImage、
  `0x2000000` 起为 UBI（`ubi0:rootfs ubi.mtd=1 rootfstype=ubifs`），环境变量区含 `bootcmd=run $modeboot`。
- **读取注意**：当前 dts 未显式配置 NAND ECC，读取会偶发单比特错误——对整片连续读 3 次，
  有 39 个 1MB 块出现过差异，每次与多数结果相差约 15~21 字节（都是零散单比特），前 4MB
  稳定。因此对 3 次读取做了逐字节多数表决：
  - 多数表决镜像 `board_info/nand_mtd0_256M_majority.bin`（256 MiB，无三读全异字节，
    sha256 `90338b6f32b0e468bc194096d20df123ddbcab865b7afa2e54c906676dc820f9`），推荐以此为准；
  - 三次独立读取 `nand_mtd0_256M.bin` / `_b.bin` / `_c.bin`（sha256 分别
    `d68dc0ce…`、`49a297a8…`、`0c92f0a8…`）保留作对照；
  - 前 128KB 三次读取一致，`sha256(:131072) = 73fb332c16090cb2…`。
