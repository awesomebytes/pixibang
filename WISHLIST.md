# Wishlist / not working

## `podman`
`podman` does not work cause of the error:

```bash
podman run --name basic_httpd -dt -p 8080:80/tcp docker.io/nginx
Error: command required for rootless mode with multiple IDs: exec: "newuidmap": executable file not found in $PATH
```

It needs root, so we can't just have a script that uses podman to run a container in a short script. It would be very nice!
But it does need the user to install `newuidmap` which needs root permissions.

## `gazebo`

`gazebo` simulation of a robot. Currently `humble` runs `gazebo` but I could not find a functional released robot simulation. `jazzy` has `gazebo` hang. I believe this can be fixed!

## `blender`

`blender` is packaged for Windows in https://prefix.dev/channels/glatzel/packages/blender but not for Linux/MacOS.

## `uv` embedded python dependencies example

I have not tried to make it yet! But we should be able to use the shebang trick to use `uv` and in the same python script set the python dependencies and run the script.