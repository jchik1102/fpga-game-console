# FPGA game console (DE10-Lite)

A small game console on a Terasic DE10-Lite (MAX 10). The FPGA runs the games and draws the picture; the PC shows it in a window, sends the keyboard and stores the games, over the board's USB port. **It has a menu and six games: Snake, Minesweeper, Blackjack, Tetris, Breakout and a first-person 3D maze.** A small 3D GPU written for it draws the maze in one FPGA image. In another FPGA image, a small neural network plays Snake on the systolic-array accelerator from [tensor-accelerator](https://github.com/jchik1102/tensor-accelerator).

<img src="docs/demo.gif" width="480" alt="The menu, the 3D maze, the network playing Snake, then Snake, Tetris, Breakout, Minesweeper and Blackjack, played by scripts on the board">

*Recorded from the board: every picture was drawn by the FPGA and received over USB. Scripts pressed the keys. This is the image with the GPU, which draws the maze; the network, in the second game, runs on the CPU here.*

| Menu | Snake | Minesweeper |
| --- | --- | --- |
| ![Menu](results/board/menu.png) | ![Snake](results/board/snake.png) | ![Minesweeper](results/board/game_minesweeper.png) |
| **Blackjack** | **Tetris** | **Breakout** |
| ![Blackjack](results/board/game_blackjack.png) | ![Tetris](results/board/game_tetris.png) | ![Breakout](results/board/game_breakout.png) |
| **3D Maze** | | |
| ![3D Maze](results/board/game_3d_maze.png) | | |

## How it works

- **Hardware** (`rtl/console_top.sv`): the RV64IM pipeline SoC from [riscv-soc](https://github.com/jchik1102/riscv-soc) at 50 MHz, with its caches and SDRAM controller, and a JTAG UART in place of the serial one. The CPU draws everything, except the maze's 3D view in the image with the GPU.
- **Kernel** (`sw/kernel/`, C, no OS): draws a 160x120, 16-colour picture into on-chip RAM 30 times a second, compares it with what the PC last received and sends only the 8x8 tiles that changed. Keys arrive by interrupt. If the PC stops reading, the kernel drops the link after 250 ms, carries on, and starts again when the PC sends anything.
- **Games** (`sw/games/`): separate programs, sent from the PC when picked in the menu, checked by the kernel (header, bounds, CRC-32) and run from SDRAM. A game only gets a table of drawing functions and two calls, `init` and `update`, so it also compiles on the PC for its tests.
- **Recovery:** Esc always returns to the menu, by interrupt, even if a game is stuck. A trap or an update longer than two seconds also ends the game and shows why. There is no memory protection, so a game that overwrites the kernel would still need KEY0.
- **Link:** packets with a CRC and sequence number. After any damaged or missing packet the PC asks for the whole screen. One file, [protocol.json](protocol/protocol.json), defines the constants for the C and Python sides.
- **GPU** (`rtl/gpu/`, in a third FPGA image): draws textured triangles with a depth buffer and packs the changed tiles for the link. It is a small fixed-function design; the CPU still does the geometry.
- **PC window** (`console/`, Python with pygame): `python -m console`.

## Design

```
 PC (Windows, Python)                    DE10-Lite, 50 MHz
 +-----------------------+   USB/JTAG   +--------------------------------------------+
 | window   <- tiles     | <----------- | JTAG UART <- CPU <- picture (on-chip RAM)  |
 | keyboard -> key state | -----------> |              |                             |
 | games/*.gam -> loader |              |              +-> game (SDRAM, cached)      |
 +-----------------------+              |              +-> GPU or tensor accelerator |
                                        |                  (one per FPGA image)      |
                                        +--------------------------------------------+
```

**JTAG UART.** The board's USB port is only a JTAG cable, so the link uses Intel's JTAG UART. That block silently drops a byte written to a full FIFO, so the hardware in front of it reads the free space first. Quartus's library also delivers data late when the PC only listens, so the PC sends a filler byte every 8 ms.

**Packets** are COBS-coded, so a zero byte always ends one, and carry a type, a sequence number, up to 240 bytes and a CRC-16. Pictures are not acknowledged: after a lost packet the PC asks for a whole screen, which costs about 10 KB at most. Games are acknowledged, because a missing byte matters. The PC sends numbered chunks, at most eight ahead, and the board checks a CRC-32 of the whole file before it runs.

**Stopping a game.** Esc, a trap or a long update makes the interrupt handler return to the menu on a fresh stack instead of into the game. This is allowed only while the game's own code runs, so the kernel's data is never left half changed.

**The GPU.** The CPU decides what is visible, turns it into the camera's view and cuts it at the edges. The GPU does everything per triangle and per pixel.

- `sw/gpu/model.h` defines the result. It is the reference for the tests, and the software renderer on images without the GPU.
- Setup uses one shared multiplier and two dividers. The CPU needs longer than that to prepare a triangle, so more hardware would only wait.
- Pixels are drawn one per clock cycle. 1/w is interpolated once and used for the depth test and for the perspective correction, which replaces a divider with a 512-entry table and a multiplication.
- Pixels are sampled at their centre, with a rule for edges, so two triangles that share an edge draw every pixel once.
- Changed 8x8 tiles are found and packed in hardware, in the same format as the kernel's own code.
- It never holds the bus. A stuck GPU could otherwise block the interrupt that Esc and the watchdog need.
- It has 16 fixed colours, 16 textures of 16x16, no blending, no filtering and one picture buffer. 173 of the 182 memory blocks are used, mostly by the depth memory.

**The network that plays Snake** gets 176 numbers: the 13x13 cells around the head, turned so that the snake looks up, and where the food is. It learned by playing while a path-finding teacher said what it would have done in each position. The teacher sees the whole board and searches ahead. The network sees a window and answers at once, so it stays far below its teacher.

**Not verified:** pulling the USB cable, other temperatures, another board, and any formal proof of the console's own RTL outside the GPU.

## Results, the 3D GPU and the maze

3D Maze is a first-person game: find the key, then the door, on three levels. It runs on every image. With the GPU, `rtl/gpu/` draws it; without, a C renderer that follows the same arithmetic does.

**On one DE10-Lite** ([log](results/board/gpu.log)), the same game file on the image without and with the GPU:

| | Software, image without the GPU | GPU |
| --- | --- | --- |
| Drawing 200 fixed views, geometry included, average | 85.68 ms | 0.90 ms, **94.8 times as fast** |
| The slowest of these views | 110.03 ms | 1.25 ms |
| Walk of 300 pictures, with sending over USB | 11.9 pictures/s | 30 pictures/s, the limit of the console's clock |
| Slowest pack and send since the start, waiting for the link included | 8.10 ms | 6.08 ms |

- All 200 pictures of the GPU equal the software's, and no packets were lost or damaged.
- **The baseline** is C at -O2 on the same 50 MHz CPU. It repeats the GPU's arithmetic exactly and keeps its depth memory in SDRAM. A renderer designed for this CPU would be faster, so this is not a comparison with the best possible software.
- The whole game gains less than the drawing: 30 pictures/s against 11.9.
- **Ten minutes of the maze** with scripted keys ([log](results/board/maze_long_gpu.log)): 17,999 frames, 599 of 599 framebuffer CRCs equal, no lost or damaged packets. The slowest picture took 22.3 ms to send; the cause was not looked into. All other games also run on this image ([log](results/board/games_gpu.log)).
- **Recovery:** the console checks listed under milestone 2 (crash, hang, damaged file, PC program restarted, absent or stalled) also pass on this image, and the maze was stopped with Esc at random moments and started again 40 of 40 times ([log](results/board/console_gpu.log)).
- **Whole screens of the 2D games**, asked for one after another: 13.7 to 15.0 a second with the GPU's packing ([log](results/board/full_screen_gpu.log)), 13.2 to 14.7 without ([log](results/board/full_screen_recheck.log)). Here the link and the asking set the pace, not the packing.

**Checks without the board**

| Check | Result |
| --- | --- |
| GPU against the C model, simulated ([log](results/sim/gpu_sim.log)) | 2,400 scenes, 1,200 of them random maze views: every pixel and every depth value equal |
| GPU's packets against the kernel's own encoder | every byte equal, in the same runs |
| Injected bugs ([log](results/sim/gpu_mutants.log)) | 53 of 53 caught |
| Formal proofs ([log](results/formal/gpu.log)) | unbounded: the bus port answers each request once, within two cycles. Also unbounded, but **assuming** that triangle setup only hands over boxes inside the screen: no write leaves the picture or the depth memory. That assumption is not proved; it is an assertion checked in every simulation |
| Whole console in XSim ([log](results/sim/console_sim_gpu.log)) | the kernel plays the maze on the GPU, also when Esc stops it while it draws |
| Maze rules | C code equal to a separate Python version, step by step; 30 of 30 random games can be finished |
| Data per picture ([log](results/sim/maze_frames.log)) | mean 1,801 bytes, 95% below 2,267, two ticks of movement apart |

**The image with the GPU** uses 28,993 logic elements (58%) and 173 M9K blocks (95%), with +0.358 ns setup and +0.149 ns hold slack at 50 MHz, fitter seed 1 ([summary](results/fit/console.txt)). Two other seeds missed 50 MHz by 0.126 and 0.309 ns, on paths inside the CPU ([seeds](results/fit/gpu_seeds.txt)).

## Results, the network that plays Snake (milestone 5)

A 176-72-32-3 INT8 network picks each turn from the 13x13 cells around the snake's head and the direction of the food. It was trained in PyTorch to imitate a path-finding player ([training log](results/nn/training.log)). The game computes every move on tensor-accelerator's 4x4 array, and again with a C loop on the CPU to compare.

**On one DE10-Lite**, 150 s ([log](results/board/ai.log)):

| Check | Result |
| --- | --- |
| Outputs against tensor-accelerator's Python integer model | equal in all 3,891 moves; 8 games finished, 23 to 51 apples each |
| Network on the CPU, C loop at -O2, weights in SDRAM | median 702,800 cycles (14.06 ms) |
| Network on the accelerator, with writing inputs and reading outputs | median 14,004 cycles (0.28 ms), **50.2 times faster than that loop** |
| Turning the board into the network's inputs, on the CPU | median 5,440 cycles (0.11 ms) |
| Framebuffer CRCs | 29 of 29 equal, no packets lost or damaged |

Loading the weights once per game start is not counted.

**How well it plays**, 2,000 games each on the same unseen seeds, simulated on the PC with the integer model ([log](results/nn/evaluation.txt)). A full board is 213 apples.

| Player | Mean apples | Median | Best |
| --- | --- | --- | --- |
| Simple rules (move toward the food, avoid what is next to the head) | 26.8 | 26 | 63 |
| **The network, INT8** | **39.1** | **40** | **69** |
| The path-finding player it learned from | 207.4 | 211 | 213 |

It ate more than the simple player in 79.7% of the games. All of its games (100.0%) ended in a crash. It sees only the cells around the head and does not search ahead, so it can shut itself in.

**The image with the accelerator** uses 30,616 logic elements (62%) and 128 M9K blocks (70%), with +0.833 ns setup and +0.054 ns hold slack at 50 MHz, fitter seed 4 ([summary](results/fit/console.txt)). All games also run on it ([log](results/board/games_tensor.log)). On the image without it, the network runs on the CPU.

## Results, the games

Each game picked from the menu on one DE10-Lite and played for 20 s with scripted keys ([log](results/board/games.log)). A frame is 33 ms.

| Game | File, bytes | Request to running | Framebuffer CRCs equal | Frames in 20 s | Slowest frame, draw + send | Link use |
| --- | --- | --- | --- | --- | --- | --- |
| Snake | 2,960 | 72 ms | 19 of 19 | 600 | 3.9 + 2.7 ms | 0.5 KB/s |
| Minesweeper | 4,728 | 112 ms | 19 of 19 | 599 | 5.5 + 8.6 ms | 1.5 KB/s |
| Blackjack | 5,072 | 113 ms | 19 of 19 | 599 | 5.1 + 5.1 ms | 4.1 KB/s |
| Tetris | 4,392 | 113 ms | 19 of 19 | 599 | 3.7 + 5.5 ms | 1.0 KB/s |
| Breakout | 3,568 | 118 ms | 19 of 19 | 600 | 4.8 + 6.5 ms | 1.3 KB/s |
| AI plays Snake, on the CPU | 22,904 | 447 ms | 19 of 19 | 599 | 14.6 + 1.8 ms | 1.5 KB/s |
| 3D Maze, drawn by the CPU | 10,688 | 227 ms | 19 of 19 | 216 | 108.7 + 10.5 ms | 8.1 KB/s |
| 3D Maze, image with the GPU | 10,688 | 227 ms | 19 of 19 | 598 | 2.1 + 4.3 ms | 12.2 KB/s |

The table is from the image without accelerators, except for the last row ([log](results/board/games_gpu.log)). Without the GPU the maze draws fewer pictures but moves at the same speed. In an earlier run of these tests, whose log this one replaced, the network game drew 556 frames instead of about 600. The cause is not known. It kept 30 frames/s in [four runs after that](results/board/ai_cpu_frames.log) and in this one.

No packets were damaged or lost. The draw and send times are each the slowest seen, not necessarily in the same frame. None of the games needed a new FPGA image.

## Results, the console (milestone 2)

**On one DE10-Lite** ([log](results/board/console_m2.log)), scripted, through the window's own code. The numbers are from the kernel before the GPU was added; the same checks were repeated and pass with the current kernel on [this image](results/board/console_recheck.log) and on [the one with the GPU](results/board/console_gpu.log):

| Check | Result |
| --- | --- |
| Load Snake (2,960 bytes), alternating with another game | 20 of 20; request to running median 112 ms, max 122 ms |
| Load a file padded to 100,000 bytes | 3 of 3; median 1.18 s, 84 KB/s (1.92 s and 2.11 s in earlier runs) |
| Snake played for 60 s by a script that sees only the received picture | 38 apples eaten, 19 of 19 framebuffer CRCs equal |
| Moving test card for 20 s | 30.00 frames/s, 600 of 600 frames received, 1.54 KB/s |
| Key sent to picture received, 200 samples | median 45.1 ms, 95th percentile 69.7 ms, max 72.1 ms (108.4 ms in an earlier run) |
| Game that crashes | back in the menu 5 of 5, last after 0.10 s |
| Game that hangs | back in the menu 5 of 5, last after 2.09 s by the watchdog; 5 of 5 by Esc before that |
| Damaged game file | refused |
| PC program restarted | during a load: 5 of 5 loaded and ran; otherwise 20 of 20 reconnected, the last in 1,092 ms |
| PC absent for 8 s, or stalled for 8 s with the session kept | recovered; 1,095 ms to a whole screen, and 30 more frames within 1,061 ms |
| Damaged or lost packets | 0 in either direction (test card run and the checks before it) |

The kernel sent whole screens at 34 to 38 KB/s when asked for one after another, about 14 a second ([log](results/board/full_screen.log); before the GPU was added).

The key delay includes up to 33 ms of waiting for the next frame, but not the keyboard or the monitor. In Snake a turn first waited for the snake's next step. It is now made at once: key sent to turn seen fell from a median of 162 ms to 45 ms at the starting speed, 60 turns each ([log](results/board/turn_delay.log), measured before the GPU was added).

**By hand:** Snake was played on the real keyboard (the other games were not) ([1](results/board/hands_on_1.log), [2](results/board/hands_on_2.log)), and pressing KEY0 during a game brought the menu back without restarting the PC program. Pulling the USB cable was not tested.

Quartus's JTAG library fetches data late when the PC only listens: the first run had a median key delay of 245.9 ms ([log](results/board/console_m1_no_nudge.log)). The PC now sends a filler byte about every 8 ms, which the kernel skips.

**FPGA image without the accelerator** (since [milestone 1](results/board/console_m1.log) it has a new kernel in the boot ROM, and the RTL has an accelerator option that is off here)**:** 22,781 logic elements (46%), 95 M9K blocks (52%), +0.531 ns setup and +0.151 ns hold slack at 50 MHz, worst of all corners, fitter seed 4 ([summary](results/fit/console.txt)).

**Simulation and tests**

- The whole console in XSim, with the CPU running the kernel, an SDRAM model and a scripted PC ([log](results/sim/console_sim.log)): the picture decoded by the PC code equals the framebuffer read out of the FPGA's RAM in all 249 frames compared. Thirteen scenarios cover playing and switching games, a crash, a hang, a bad game file, lost chunks, a PC program that hangs or restarts (also during a load), damaged packets, KEY0, the network's moves on the accelerator, and the maze drawn by software. The image with the GPU passes 13 scenarios, 311 frames ([log](results/sim/console_sim_gpu.log)).
- [51 tests](results/sim/python_tests.log) on the PC, with the games and the kernel's code compiled from the same C files:
  - Snake, Minesweeper, Tetris and 3D Maze match separate Python versions of their rules, step by step, over random and purposeful play. This caught a Tetris piece that could be turned out of the top of the board and then written outside its array.
  - Blackjack: 4,000 hands with the totals, the dealer's play and the money checked. Breakout: checks on every frame (which bricks go, points, speed, lives) through several walls.
  - The kernel's loader works against the PC's over a link that loses or damages 10% of its packets, and refuses bad files. The packet and drawing code is tested with random input.
  - Fuzzing sends random and damaged packets to the kernel's code, under GCC's address and undefined-behaviour sanitizers, and to the PC program. It found an intact packet of the wrong length that stopped the PC program; fixed. 9 of 9 bugs put into the kernel's code are caught.
- The JTAG UART block has its own bench and six broken copies, in riscv-soc. Here it also gets [constrained-random traffic](results/sim/jtag_random.log): 5 seeds, 11 assertions, 100% of the functional coverage bins, 13 of 13 injected bugs caught.
- The accelerator's bus bridge: [187,639 checked accesses](results/sim/tensor.log) with random stalls, and 10 of 10 broken copies caught.
- riscv-soc's full regression passes [before](results/riscv-soc/before/summary.txt) and [after](results/riscv-soc/after/summary.txt) its change. These are all the checks of `make test`, run as parallel groups in separate clones; its last step, which refreshes riscv-soc's own `results/`, is not run. The S8 board image rebuilt from the changed revision has the same size and timing summaries as before. The other flows it touches: [flows.txt](results/riscv-soc/flows.txt). For the accelerator port, the [same regression](results/riscv-soc/tensor/summary.txt) passes, the rebuilt S8 board image has the [same size and timing summaries](results/riscv-soc/s8_tensor.txt), and Questa, Quartus synthesis, Vivado, the DDR3 simulation and the Arty build pass ([flows](results/riscv-soc/flows_tensor.txt)).
- tensor-accelerator's regression passes [before](results/tensor-accelerator/before.txt) and [after](results/tensor-accelerator/after.txt) its memory sizes became parameters. Its 20 injected RTL bugs are still caught, and its formal proofs still pass.
- A GitHub Actions workflow runs the PC tests, lint and generated-file checks. It has only been tried locally, in fresh clones.

## Milestone 0: USB link test

`rtl/link_engine.sv` drives Intel's JTAG UART directly, with no CPU. It sends, checks or echoes a pseudo-random byte pattern on command, so a lost, repeated or changed byte is detected. The PC side (`scripts/link_test.py`) reaches the JTAG UART from Python through Quartus's `jtag_atlantic.dll`.

Measured on one DE10-Lite, two runs per image, 1 MiB each way per run (KB = 1000 bytes):

| JTAG UART FIFO, each way | Board to PC | PC to board | Round trip, median | Byte errors | Logs |
| --- | --- | --- | --- | --- | --- |
| 64 bytes | 244.4, 238.7 KB/s | 198.7, 197.7 KB/s | 36.00, 36.01 ms | 0 | [run 1](results/board/link_f6_run1.log), [run 2](results/board/link_f6_run2.log) |
| 2048 bytes | 243.3, 238.2 KB/s | 236.3, 233.8 KB/s | 16.02, 16.68 ms | 0 | [run 1](results/board/link_f11_run1.log), [run 2](results/board/link_f11_run2.log) |

- All 256 byte values were received in every run.
- A round trip is 13 bytes out and 8 back, 200 samples. The longest single one was 70.54 ms (2048-byte image, run 2).
- Calling the library's `flush()` after each write raises the median round trip to about 108 ms, so the link code should not call it per key press. Data leaves without it.
- An earlier run of each image timed round trips with `flush()` and missed the 50 ms limit (about 108 ms). The tool was then changed to send without it, and those first logs were overwritten. Every log kept here has both timings.
- These rates are for this test engine. A CPU feeding the link may be slower.

Both images meet 50 MHz: 818 logic elements and 2 M9K blocks with 64-byte FIFOs, 868 and 4 with 2048-byte FIFOs ([fit summary](results/fit/link_test.txt)).

In simulation (XSim, against a behavioural model of the JTAG UART) the engine passes [17,035 checks](results/sim/link_good.log) at four PC speeds, with stalls, a corrupted byte and a timeout. Two broken copies are both caught: [no free-space check](results/sim/link_no_credit.log) and [empty reads taken as data](results/sim/link_ignore_rvalid.log). The PC tool is [tested](results/sim/python_tests.log) against a fake board.

## Commands

[riscv-soc](https://github.com/jchik1102/riscv-soc) and [tensor-accelerator](https://github.com/jchik1102/tensor-accelerator) must be checked out next to this repo (`../riscv-soc` and `../tensor-accelerator`). Tools: Quartus 24.1std Lite, Vivado 2025.2, 64-bit Python 3.13 on Windows, and the RISC-V GCC in WSL.

```
python -m venv .venv; .venv/Scripts/pip install pygame        # once
python3 scripts/build_kernel.py                               # WSL: kernel for the board and for simulation
python3 scripts/build_games.py                                # WSL: games/*.gam and the test games
quartus_sh -t fpga/console.tcl 4                              # board image, fitter seed 4
quartus_sh -t fpga/console.tcl 4 4                            # the same with the accelerator (build/console_ta_s4)
quartus_pgm -m JTAG -o "p;build/console_s4/output_files/console_s4.sof"
.venv/Scripts/python -m console                               # the window; arrows, Enter, Space, Esc

python3 scripts/run_tests.py                                  # WSL (gcc): rules, loading, protocol
python scripts/gen_protocol.py --check                        # generated constants are up to date
python scripts/run_console_sim.py                             # whole-console simulation
.venv/Scripts/python scripts/console_board_test.py            # programs the board and runs the checks above
.venv/Scripts/python scripts/games_board_test.py              # plays every game on the board
.venv/Scripts/python scripts/ai_board_test.py --program       # the network on the accelerator image
.venv/Scripts/python scripts/record_demo.py                   # docs/demo.gif, from the board
bash scripts/lint.sh                                          # WSL: Verilator lint
python scripts/run_jtag_random.py                             # random JTAG UART traffic and injected bugs
python scripts/run_tensor_sim.py                              # accelerator bridge and broken copies
bash scripts/build_gpu_sim.sh; cd build/gpu; ./gpu_sim 1 300  # WSL: the GPU against the C model
bash scripts/run_gpu_formal.sh                                # WSL: the GPU's proofs
python3 scripts/run_gpu_mutants.py                            # WSL: 53 injected bugs
python scripts/run_console_sim.py --gpu                       # the whole console with the GPU
quartus_sh -t fpga/console.tcl 1 gpu                          # the image with the GPU
.venv/Scripts/python scripts/gpu_board_test.py                # the maze by software and by the GPU, on the board
python nn/train.py --minutes 40 --out build/nn                # WSL, tensor-accelerator's Python environment
python nn/export.py build/nn/model.pt; python nn/evaluate.py  # the same: INT8 network, then its scores
.venv/Scripts/python scripts/hands_on_test.py                 # the window, with a log of what happened
pwsh scripts/regress_riscv_soc.ps1 -Tag <name> -Revision main # riscv-soc's regression in parallel clones

pwsh scripts/run_link_sim.ps1                                 # milestone 0: simulation and two broken copies
quartus_sh -t fpga/link_test.tcl 11                           # milestone 0 image (2^11-byte FIFOs; 6 for 64)
python scripts/link_test.py --fifo 11                         # milestone 0 measurement
python scripts/fit_summary.py                                 # size and timing of the built images
```

The font is from [font8x8](https://github.com/dhepper/font8x8) by Daniel Hepper (public domain).
