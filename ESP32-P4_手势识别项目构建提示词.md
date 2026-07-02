# ESP32-P4 手势识别项目构建提示词

> 本文件用于交给 Claude 执行，目标是基于乐鑫官方 ESP-DL 仓库构建并烧录一个 ESP32-P4 手势识别项目。

---

```
你是一名资深嵌入式 AI 工程师。请基于乐鑫官方 ESP-DL 仓库的 `hand_gesture_recognition` 示例，在本机上为我构建一个完整的 ESP32-P4 手势识别项目，并完成编译和烧录。

【硬件与环境】
- 目标芯片：ESP32-P4-C5
- 串口端口：COM10（Windows 系统）
- 开发框架：ESP-IDF v5.3 或更高版本（推荐 v5.4）
- 推理框架：ESP-DL（espressif/esp-dl）
- 应用框架：ESP-WHO（如示例需要摄像头/显示等外设集成）

【项目目标】
在 ESP32-P4-C5 上运行预训练 INT8 量化手势识别模型 `mobilenetv2_0_5_s8_v1_p4`，支持识别 10 种手势：
one, two, three, four, five, like, ok, no_gesture, call, dislike
（源自 HaGRID 数据集，外加一个 no_hand 类）

【执行步骤】

1. 环境检查与准备
   - 检查 ESP-IDF 是否已安装，并激活相应的环境变量（export.bat / export.ps1）。
   - 确认 `idf.py --version` 可正常输出。
   - 确认 Python 环境可用，并安装 `esp-ppq`（模型量化工具，如需自定义模型时使用）。
   - 确认 COM10 端口已连接设备，可通过 `mode` 命令或设备管理器验证。

2. 创建项目
   在合适的工作目录下执行：
   ```
   idf.py create-project-from-example "espressif/esp-dl=3.3.5:hand_gesture_recognition"
   ```
   进入生成的项目目录，查看其 `CMakeLists.txt`、`main/` 下的源码以及 `sdkconfig.defaults`。

3. 设置目标芯片
   ```
   idf.py set-target esp32p4
   ```

4. 配置项目（menuconfig）
   运行 `idf.py menuconfig`，按需配置以下选项：
   - Component config → ESP-DL → Hand Gesture Classification
     - Default Model: `mobilenetv2_0_5_s8_v1`
     - Model Location: 根据实际硬件选择
       * Flash rodata（默认，无需额外分区）
       * Flash partition（需将 `partitions2.csv` 设为自定义分区表）
       * SD Card（需在 `CONFIG_HAND_GESTURE_CLS_MODEL_SDCARD_DIR` 指定路径，默认 `models/p4`）
   - 若使用 Flash partition：
     - Component config → Partition Table → Custom partition CSV file: `partitions2.csv`
   - 根据开发板配置摄像头型号（SC2336 / OV5640 等）和显示接口（MIPI-DSI 等）。

5. 编译
   ```
   idf.py build
   ```
   如遇内存不足，可在 menuconfig 中调整：
   - `CONFIG_ESP_DL_INTERNAL_RAM_SIZE`
   - 启用 PSRAM（ESP32-P4 默认有 PSRAM）
   - 启用双核调度

6. 烧录与监控（关键参数）
   使用 COM10 端口进行烧录并打开串口监视器：
   ```
   idf.py -p COM10 flash monitor
   ```
   烧录波特率默认 460800，如需调整可加 `-b 921600`。

7. 验证识别效果
   - 串口监视器应输出类似日志：
     ```
     I (1942) hand_gesture_recognition: category: one, score: 0.999957
     ```
   - 对摄像头做出对应手势（如 "one"、"two"、"five"、"ok"、"like" 等），观察识别结果是否正确。
   - ESP32-P4 单帧推理约 28.5ms（128×128×3 输入），可达到实时帧率。

8. 异常处理
   - 如烧录失败：检查 COM10 是否被其他程序占用，必要时换用更慢波特率 `-b 115200`。
   - 如识别不准：检查摄像头曝光、光照条件；确认模型文件完整未损坏。
   - 如内存不足：优先将模型放置于 PSRAM 或 SD Card。
   - 如缺少摄像头驱动：参考 esp-who 仓库的 `examples/hand_gesture_recognition` 完整工程。

【交付物】
1. 可编译运行的完整工程目录
2. 烧录成功的串口日志截图或文本输出
3. 实际手势识别测试结果（至少测试 one/two/five/ok 四种手势）
4. 如有自定义修改，说明修改内容与原因

【参考资料】
- ESP-DL 仓库：https://github.com/espressif/esp-dl
- 手势识别模型文档：https://github.com/espressif/esp-dl/blob/master/models/hand_gesture_recognition/README.md
- ESP-WHO 仓库：https://github.com/espressif/esp-who
- ESP-DL 快速入门：https://docs.espressif.com/projects/esp-dl/en/latest/getting_started/readme.html
- HaGRID 数据集：https://github.com/hukenovs/hagrid

请按上述步骤逐步执行，每一步完成后简要汇报当前状态与下一步计划，遇到问题及时反馈并给出解决方案。
```

---

## 附录：背景信息

### 仓库来源

| 项目 | 地址 | 说明 |
|---|---|---|
| espressif/esp-dl | https://github.com/espressif/esp-dl | 核心推理框架，含手势识别示例 |
| espressif/esp-who | https://github.com/espressif/esp-who | 应用层框架，含完整摄像头/显示集成 |

### 模型性能参考（ESP32-P4）

| 名称 | 输入 (h×w×c) | 预处理 (ms) | 推理 (ms) | 后处理 (ms) |
|---|---|---|---|---|
| mobilenetv2_0_5_s8_v1_p4 | 128×128×3 | 0.9 | 28.5 | 0.2 |

### 支持手势类别（共 10 + 1）

`one`, `two`, `three`, `four`, `five`, `like`, `ok`, `no_gesture`, `call`, `dislike`

数据集来源：[HaGRID](https://github.com/hukenovs/hagrid)

### 期望输出示例

```
I (1942) hand_gesture_recognition: category: one, score: 0.999957
I (1952) main_task: Returned from app_main()
```
