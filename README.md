# 墨案迷你阅 Plus (Moaan inkPalm Plus) Windows 完整 Root 与调优教程

> **适用机型**：墨案迷你阅 Plus（`inkPalmPlus`，Rockchip RK3566，Android 11，A/B 双槽位）  
> **实测环境**：Windows 10 / 11（全程 Windows 原生操作，无需 Linux，无需 WSL2）  
> **致谢与参考**：本仓库 Fork 自 [panicopticon/MoaanInkPalmPlusRoot](https://github.com/panicopticon/MoaanInkPalmPlusRoot)，同时参考了 [lianyanjiajia/MoaanInkMix7Root](https://github.com/lianyanjiajia/MoaanInkMix7Root) 的动态特征码修补与 Fastboot 刷入思路。

---

## ⚠️ 刷机前必读（保命铁律）

1. **严禁直接刷网上别人打包的 `uboot` / `boot` 镜像**：不同批次固件可能存在差异，必须**从本机原厂提取、动态修补、再刷回本机**。
2. **全程只动当前活跃槽位，严禁碰备用槽位**：假设当前活跃槽位是 `_a`，则只刷 `uboot_a` 和 `boot_a`，完全保留原厂 `uboot_b` 与 `boot_b` 作为救砖退路（如果活跃槽位是 `_b` 则反之）。
3. **Magisk 版本强烈建议使用 `v27.0`**：在墨案 Android 11（Kernel 4.19）上，v27.0 兼容性与 Root 弹窗授权最稳定；不建议盲目追新。
4. **Windows 下不建议用 WSL2 + `usbipd` 穿透 Rockusb**：`usbipd` 切换 USB 时会触发总线重置，极易导致 RK3566 从 Loader 掉入 Maskrom；直接使用 **Windows 原生 `rkdeveloptool.exe` + WinUSB 驱动** 是最稳妥、最快的路径。
5. **RKDevTool GUI 的限制说明**：瑞芯微开发工具（RKDevTool v2.96）前端屏蔽了 32MB 以上地址的导出（报 `device did not support to read`），因此导出 `boot` 分区必须使用开源命令行 `rkdeveloptool.exe`。

---

## 一、核心原理简述

墨案 RK3566 原厂 U-Boot 在 Rockusb Loader 模式下存在 **32MB（`0x10000` 扇区）读取限制**：
- 任何超过前 32MB 的闪存读取请求都会被填充为无意义的 `0xCC` 字节；
- 而真正的内核分区 `boot_a` 位于 40MB 处（LBA `0x00014000`），直接读取无法拿到有效内核。

**整体流程**：
```text
备份本机原厂 uboot_a (位于 8MB 处，不受 32MB 限制)
  └─> 解包 uboot.bin -> 将 32MB 校验跳转 b.ls (49 01 00 54) 改为无条件跳转 b (0A 00 00 14)
        └─> 重算 FIT DTB 内嵌 SHA256 并重新封装 -> 仅刷回 uboot_a -> 重启生效
              └─> 再次进 Loader 读出真实 boot_a (96MB, ANDROID! 魔数)
                    └─> 用 Magisk v27.0 修补 -> fastboot 仅刷入 boot_a -> 重启完成 Root
```

---

## 二、工具与环境准备

新建工作目录（例如 `D:\moaan_root`），准备以下工具：

1. **Android Platform Tools**（含 `adb.exe`、`fastboot.exe`，并加入系统 `PATH`）
2. **Python 3.10+**，并安装 `fdt` 依赖：
   ```powershell
   pip install fdt
   ```
3. **Windows 原生 `rkdeveloptool.exe`**（需同目录包含 `libusb-1.0.dll`、`msvcp140.dll`、`vcruntime140.dll`，可从 [cpebit/rkdeveloptool-bin](https://github.com/cpebit/rkdeveloptool-bin/tree/master/bin) 获取）
4. **Zadig**（免安装驱动切换工具，[zadig-2.9.exe](https://github.com/pbatard/libwdi/releases)）
5. **Magisk v27.0**：从官方 Release 下载 [Magisk-v27.0.apk](https://github.com/topjohnwu/Magisk/releases/tag/v27.0)
6. **修补脚本**：
   - 使用本仓库自带的 [`moaan_uboot_img.py`](./moaan_uboot_img.py) 进行 FIT U-Boot 解包与重封装；
   - 在工作目录新建动态特征码修补脚本 `dynamic_patch_uboot.py`（不写死版本号，自动唯一匹配特征码）：

```python
#!/usr/bin/env python3
"""Dynamic RK3566 U-Boot 32MB read-limit (0xCC) patcher for Moaan InkPalm Plus."""
import hashlib, sys
from pathlib import Path

PATTERN = bytes.fromhex("9F4040F149010054F30302AA81198052")
OLD_INSN = bytes.fromhex("49010054")  # b.ls
NEW_INSN = bytes.fromhex("0A000014")  # b
INSN_REL_OFFSET = 4

def main() -> None:
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <uboot.bin> <uboot_patched.bin>")
        sys.exit(1)

    data = Path(sys.argv[1]).read_bytes()
    matches, start = [], 0
    while (idx := data.find(PATTERN, start)) != -1:
        matches.append(idx)
        start = idx + 1

    print(f"Size: {len(data)}, Orig SHA256: {hashlib.sha256(data).hexdigest().upper()}")
    if len(matches) != 1:
        print(f"ERROR: Expected 1 match, found {len(matches)}. Aborting.")
        sys.exit(2)

    off = matches[0] + INSN_REL_OFFSET
    assert data[off:off+4] == OLD_INSN
    patched = data[:off] + NEW_INSN + data[off+4:]
    Path(sys.argv[2]).write_bytes(patched)
    print(f"Patched at {hex(off)}, New SHA256: {hashlib.sha256(patched).hexdigest().upper()}")

if __name__ == "__main__":
    main()
```

---

## 三、第一步：设备体检与安装 Magisk

1. 在墨案迷你阅 Plus 上开启 **开发者选项 -> USB 调试**，用数据线连接电脑，并在设备上点击「允许 USB 调试」。
2. 在 PowerShell 中确认连接状态与当前活跃槽位：
   ```powershell
   adb devices
   adb shell getprop ro.product.model
   adb shell getprop ro.build.fingerprint
   adb shell getprop ro.boot.slot_suffix
   adb shell getprop ro.boot.flash.locked
   ```
   - 确认型号为 `inkPalmPlus`、`flash.locked` 为 `0`（未锁）。
   - **记下 `ro.boot.slot_suffix` 的值**（通常为 `_a`，下文均以 **`_a` 槽**为例；若你的设备为 `_b` 槽，请将下文所有 `uboot_a`/`boot_a` 对应地址换成 `uboot_b`/`boot_b`）。
3. 先把 `Magisk-v27.0.apk` 安装到设备上备用：
   ```powershell
   adb install -r Magisk-v27.0.apk
   ```

---

## 四、第二步：进入 Loader 模式并配置 WinUSB 驱动

1. 通过 ADB 重启进入 Rockchip Loader 模式：
   ```powershell
   adb reboot loader
   ```
   等待约 5~6 秒，屏幕保持静止属于正常现象（此时 ADB 会断开）。
2. 为 `rkdeveloptool.exe` 配置 **WinUSB** 驱动（只需配置一次）：
   - 右键以管理员身份运行 **`zadig-2.9.exe`**；
   - 点击顶部菜单 **Options -> List All Devices**；
   - 在下拉列表中选择 **`USB download gadget`**（确认下方 USB ID 为 **`2207` `350A`**）；
   - 右侧目标驱动选择 **`WinUSB`**，点击 **Replace Driver**，等待提示成功。
3. **关键细节（必看）**：
   - Zadig 首次替换驱动瞬间会重置一次 USB，导致设备临时从 Loader 掉回 Maskrom（此时 `rkdeveloptool.exe ld` 显示 `Maskrom` 属正常现象）。
   - 此时只需：**拔掉 USB 线 -> 长按电源键约 20 秒强制断电 -> 松开后再长按电源键正常开机进 Android -> 插回数据线 -> 再次执行 `adb reboot loader`**。
   - 第二次进入 Loader 会直接命中刚装好的 WinUSB 驱动，验证命令：
     ```powershell
     .\rkdeveloptool.exe ld
     .\rkdeveloptool.exe ppt
     ```
     看到 **`Loader`** 和完整的 GPT 分区表即彻底打通！

### 墨案迷你阅 Plus 实测 GPT 关键分区表
| 分区名 | 起始 LBA (Hex) | 扇区数 (Hex) | 大小 |
|---|---|---|---|
| `uboot_a` | `0x00004000` | `0x00002000` | 4 MB |
| `uboot_b` | `0x00006000` | `0x00002000` | 4 MB |
| `boot_a` | `0x00014000` | `0x00030000` | 96 MB |
| `boot_b` | `0x00044000` | `0x00030000` | 96 MB |

---

## 五、第三步：备份、动态修补并刷入 U-Boot

1. **备份原厂 `uboot_a` 和 `uboot_b`**（妥善保存，切勿覆盖）：
   ```powershell
   .\rkdeveloptool.exe rl 0x4000 0x2000 uboot_a_orig.img
   .\rkdeveloptool.exe rl 0x6000 0x2000 uboot_b_orig.img
   ```
   确认两个文件大小严格为 `4,194,304` 字节（4 MB）。

2. **解包 -> 动态修补 -> 重封装 -> 反向校验**：
   ```powershell
   python moaan_uboot_img.py d uboot_a_orig.img uboot_a.bin
   python dynamic_patch_uboot.py uboot_a.bin uboot_a_patched.bin
   python moaan_uboot_img.py p uboot_a_orig.img uboot_a_patched.bin uboot_a_patched.img
   # 反向解包校验封装后的 FIT DTB 哈希无误
   python moaan_uboot_img.py d uboot_a_patched.img uboot_a_verify.bin
   ```
   确保四条命令全部正常退出且无报错。

3. **仅刷入 `uboot_a` 并回读比对 MD5**（**绝不碰 `uboot_b`**）：
   ```powershell
   .\rkdeveloptool.exe wl 0x4000 uboot_a_patched.img
   .\rkdeveloptool.exe rl 0x4000 0x2000 uboot_a_readback.img
   Get-FileHash uboot_a_patched.img, uboot_a_readback.img -Algorithm MD5
   ```
   **强制检查**：两个文件的 MD5 必须**完全一致**！若不一致，立即刷回 `uboot_a_orig.img`，切勿重启。

4. **重启验证开机**：
   ```powershell
   .\rkdeveloptool.exe rd
   ```
   等待设备顺利开机进入 Android 桌面，说明 32MB 读取锁已成功解除！

---

## 六、第四步：提取真实原厂 `boot` 分区

1. 再次进入 Loader 模式：
   ```powershell
   adb reboot loader
   ```
2. 等待 5 秒，确认 `.\rkdeveloptool.exe ld` 显示 `Loader` 后，读取 `boot_a`（96 MB）：
   ```powershell
   .\rkdeveloptool.exe rl 0x14000 0x30000 boot_a_orig.img
   ```
3. **强制校验文件头（确认已突破 `0xCC` 锁）**：
   ```powershell
   python -c "from pathlib import Path; b=Path('boot_a_orig.img').read_bytes(); print('Size:', len(b), 'Magic:', b[:8], 'OK:', len(b)==100663296 and b[:8]==b'ANDROID!')"
   ```
   必须输出 **`Size: 100663296 Magic: b'ANDROID!' OK: True`**！
4. 重启回 Android 系统：
   ```powershell
   .\rkdeveloptool.exe rd
   ```

---

## 七、第五步：Magisk v27.0 修补并刷入 Root 内核

1. 等开机连上 ADB 后，推送原厂 `boot_a_orig.img` 到设备：
   ```powershell
   adb push boot_a_orig.img /sdcard/Download/boot_a_orig.img
   ```
2. **在设备上操作**：
   - 打开 **Magisk (v27.0)**；
   - 点击 **安装 -> 选择并修补一个文件**；
   - 在 `Download` 目录选中 **`boot_a_orig.img`** -> 点击 **开始**；
   - 等待提示 **`All done!`**（会在 `Download` 目录生成 `magisk_patched-27000_xxxxx.img`）。
3. 将修补后的镜像拉回电脑并校验：
   ```powershell
   $f = (adb shell "ls -t /sdcard/Download/magisk_patched-27000*.img | head -n 1").Trim()
   adb pull "$f" magisk27_boot_a.img
   python -c "from pathlib import Path; b=Path('magisk27_boot_a.img').read_bytes(); print('Size:', len(b), 'Magic:', b[:8], 'OK:', len(b)==100663296 and b[:8]==b'ANDROID!')"
   ```
4. **使用官方 `fastboot` 仅刷入 `boot_a`**（带分区名校验，最安全，不碰 `boot_b`）：
   ```powershell
   adb reboot fastboot
   # 等待约 8 秒
   fastboot devices -l
   fastboot getvar current-slot   # 确认输出 current-slot: a
   fastboot flash boot_a magisk27_boot_a.img
   fastboot reboot
   ```

---

## 八、第六步：验证 Root 权限

1. 等待设备正常开机进入桌面，打开一次 **Magisk (v27.0)**（如果弹出「需要修复运行环境」，点确定让其自动完成配置并重启一次）。
2. 在电脑 PowerShell 中执行（保持设备亮屏，在弹窗中点 **「允许」**）：
   ```powershell
   adb shell su -c "id; magisk -v"
   ```
3. 看到以下输出即宣告 Root 彻底成功：
   ```text
   uid=0(root) gid=0(root) groups=0(root) context=u:r:magisk:s0
   27.0:MAGISK:R
   ```

---

## 九、实用进阶调优（可选）

### 1. 修复重启后微信读书显示比例（DPI/PPI）异常
若重启后第一次打开微信读书字体/界面比例放大异常、重置设置后正常但重启又复现，原因通常是 `/data/system/package_app_dpi_config.xml` 中 `com.tencent.weread.eink` 被错写成了 `dpi="516"`（本机物理密度为 `276`）：
```powershell
adb shell su -c "cp -p /data/system/package_app_dpi_config.xml /data/system/package_app_dpi_config.xml.bak"
adb shell su -c "cat /data/system/package_app_dpi_config.xml" | Out-File -Encoding utf8 dpi_orig.xml
# 将 dpi="516" 改为 dpi="276" 后覆盖回 /data/system/package_app_dpi_config.xml 并重启即可根治
```

### 2. 开启 USB 调试后电脑「此电脑」不显示盘符
开启 USB 调试后设备以 `mtp,adb` 复合模式（`VID_2207&PID_0017`）连接，Windows 常未自动给 `MI_00 (MTP)` 绑定驱动：
- 打开 **设备管理器 -> 其他设备 -> `MTP`** -> 右键 **更新驱动程序** -> **浏览我的电脑** -> **让我从可用驱动列表中选取** -> **便携设备** -> **标准 MTP 设备 -> MTP USB 设备** -> 下一步安装即可。

### 3. 开启 Zygisk + LSPosed（按需）
- 在 Magisk v27.0 设置中打开 **Zygisk**，刷入经典稳定版 **`LSPosed-v1.9.2-7024-zygisk-release.zip`** 重启即可。
- 若墨案状态栏不显示 LSPosed 通知入口，可直接提取模块内管理器独立安装：
  ```powershell
  adb shell su -c "cp /data/adb/modules/zygisk_lsposed/manager.apk /data/local/tmp/lsp.apk && chmod 644 /data/local/tmp/lsp.apk"
  adb shell "pm install -r /data/local/tmp/lsp.apk && rm -f /data/local/tmp/lsp.apk"
  ```

---

## 十、常见问题与回滚救砖手册

1. **退出 Loader / Maskrom 假死**：
   - 拔掉 USB 线 -> **长按电源键约 20 秒**强制断电 -> 松开后再长按电源键正常开机。
2. **取消 Root / 还原原厂内核**：
   ```powershell
   adb reboot fastboot
   fastboot flash boot_a boot_a_orig.img
   fastboot reboot
   ```
3. **刷入 Magisk 模块导致卡开机**：
   - 若还能连接 ADB，禁用对应模块并重启：
     ```powershell
     adb shell su -c "touch /data/adb/modules/<模块ID>/disable"
     adb reboot
     ```
   - 或直接进 Fastboot 刷回原厂 `boot_a_orig.img` 开机。
4. **恢复 Windows 原厂 Rockusb 驱动（如需再次使用 RKDevTool GUI）**：
   - 在设备管理器中找到 `USB download gadget`（WinUSB），右键 **卸载设备** 并勾选删除驱动，重新插拔即可恢复 Rockusb 驱动。
5. **务必长期保留的 3 个原厂备份文件**：
   - `uboot_a_orig.img`（4 MB）
   - `uboot_b_orig.img`（4 MB）
   - `boot_a_orig.img`（96 MB）
