# Pixibang

This repository contains a collection of scripts that use the `pixi` shebang trick to quickly and easily run tools without explicitly installing them. These work on Linux/MacOS (and Windows?). Think of these as useful tools and examples of what you can do.

## The shebang trick
The trick consists in using the shebang line of a script to execute `pixi exec` with the appropiate dependencies.

```bash
#!/usr/bin/env -S pixi exec --spec python=3.12 -- python
```

This is quite similar (and compatible!) [with `uv`'s embedded dependencies](https://docs.astral.sh/uv/guides/scripts/#declaring-script-dependencies).

Note that the dependencies do get installed, but this happens in an ephemereal environment. These are created typically in `~/.cache/rattler/cache/cached-envs-v0`.

## Requirements

You just need [`pixi` installed](https://pixi.sh/latest/installation/).
```bash
curl -fsSL https://pixi.sh/install.sh | sh
```

## pixibangs
See in each folder the examples.

### ros2 tools
[ros2.sh](ros2/ros2.sh): Run ROS2 GUI tools without installation whoes.

```bash
./ros2.sh rviz2
./ros2.sh rqt_gui
./ros2.sh plotjuggler
```

[ros2_gui.py](ros2/ros2_gui.py): Automatically generate a Qt UI for the `ros2` CLI. This tool recursively calls `--help` on all the subcommands and flags to generate a UI to explore the CLI.

![ros2/ros2_gui.png](ros2/ros2_gui.png)

### desktop apps
[firefox](desktop_apps/firefox.sh): Run Firefox from an ephemereal pixi environment. You could add a python script that serves a web locally and open firefox on the local url to create a makeshift desktop-web-app, for example!


### cppyy
These are demos on how to use [`cppyy` (automatic python-C++ bindings)](https://cppyy.readthedocs.io/en/latest/) to call C++ chunks within Python without writing bindings, and thanks to the shebang trick, without managing installing a development setup (think compiler, etc).

[python_omp_parallel.py](cppyy/python_omp_parallel.py): An example on how to use OMP to compute in parallel using all your CPUs something in Python (ignore the GIL).

[python_gstreamer_short.py](cppyy/python_gstreamer_short.py): An example on how to run a gstreamer pipeline with a filter written in C++ in the script over your webcam.



## Non-functional / wishlist
See [WISHLIST.md](WISHLIST.md) for other demos/ideas I consider interesting but that currently do not work.

# Why?
Installing deep dependency trees can be painful, error prone, slow... Sharing a tool or example with someone can be frustrating, particularly with different OSes. `pixi` is a great next generation package manager that allows to avoid these issues, however, you typically still need to go through declaring a `toml` file with the dependencies, populate the environment and so on. This is great, but the shebang trick allows to avoid this hassle and go straight to the good stuff.

Note that I do not recommend using this as anything you'd call "production". But it is definitely useful and amusing.