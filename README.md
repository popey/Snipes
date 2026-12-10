# Snipes

This is a modern port of the classic 1982 text-mode game Snipes. The code has been reverse-engineered from the original DOS executable, and has 100% identical game logic. 

For more information, see the [vogons.org forum thread](https://www.vogons.org/viewtopic.php?f=7&t=49073).

### Building

#### Dependencies

SDL builds require the SDL2 and SDL2_ttf libraries.

On startup, the SDL build will attempt to load a custom font, which can be obtained separately from [here](http://kingbird.myphotos.cc/ee22d44076adb8a34d8e20df4be3730a/SnipesConsole.ttf).

#### With Visual Studio

1. Copy `config-sample.h` to `config.h` (and edit as/if desired)
2. Open and build the Visual Studio solution file (`Sniper.sln`).
   The Visual Studio project file has configurations targeting SDL and Windows console graphics.

#### With GNU Make

1. (Optional) Copy `config-sample.h` to `config.h`, and edit as desired
2. Run `make` to compile an SDL build.

For Arch Linux, you can use the [snipes-git](https://aur.archlinux.org/packages/snipes-git/) AUR package.

### Replay recording

This version automatically records replay files of played games. By default, replay files are saved to the current directory, and have a `.SnipesGame` file extension.

To play back a replay file, pass it as the first argument to the game program, e.g.:

```
$ ./snipes "2016-07-08 09.10.11.SnipesGame"
```

The snap saves replays in `~/snap/snipes/common/replays`, which persists across
snap revisions. Pass an absolute or relative replay filename to `snipes` to play
it back. The packaged font is loaded separately from the writable replay folder.

### Snap validation

CI builds and reviews the strict snap, then checks its rendered menu/gameplay,
movement and firing in a newly recorded replay, clean close, captured PulseAudio
output and playback of a relative filename containing spaces. Screenshots, logs,
audio and the generated replay accompany the build artifact. Run
`python3 scripts/installed-test.py` only in a disposable X11 desktop session with
an empty snap replay directory. The test uses generated gameplay, never existing
replays. For native development use `--native PATH --font PATH`; native mode uses
dummy audio and makes no confinement or audio-output claim.

### License

As this is a reverse-engineered port, copyright is retained by the original authors of Snipes.

This reverse-engineered source code is released with the original authors' permission.
