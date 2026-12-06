Tales of Symphonia (To-Recomp) - performance test pack
=======================================================

For the owner of the discs, on his own machine. Do not publish or share this folder: it holds the game's files.

What you need: a Linux x86-64 PC with a desktop session (Wayland or X11) and OpenGL 3.3 or newer. Nothing is installed; python3
and zip are used if present (for the per-second CPU/GPU log and the result archive).

1. Unzip the whole archive anywhere (2 GB), open a terminal in the folder.
2. ./run-test.sh                  (add --label NAME with the name of this machine, e.g. --label laptop)
3. The game starts in a window with the fps counter on, from a memory card with the saves you know. Play to the scene you were
   asked to test, with the same route as before. Quit the game normally when you are done.
4. The script prints a short summary and the name of result-<time>-<label>.zip: send that file back. It holds the game's
   per-second counters, the CPU/GPU log, the machine description (CPU, memory, GPU, driver) and the diagnostic bundles of F10.

Options (all optional):
  --threads 0|1|2   2 (default) is the new pipeline (parse thread + GL thread); 0 is the old single thread: to compare, run the
                    same route once with each, with a different --label
  --no-hw-fma       turns the hardware FMA3 path off (if the game crashes at once on an old CPU, try it and tell me)
  --eager-flush     ends a batch of draws at every register change, as the older builds did
  (by default the graphics card's vertex shader lights and transforms the vertices: model/view matrices, projection, depth, texture
   coordinates; the processor only decodes them. The summary has a "GPU lighting" and a "GPU transform" line.)
  --cpu-vertex      the processor lights and transforms the vertices, as it did before the shader: to compare, run the same route once with and once
                    without, with different --label names (fps, CPU use and the "microseconds per draw" of the summary). If a picture looks
                    wrong (a surface fighting another, things missing or stretched near the camera, text, particles, lines, textures sliding on
                    moving surfaces), run it again with --cpu-vertex and tell me which one shows it
  --gpu-light       the shader lights the vertices, the processor transforms them
  --gpu-xform       the shader lights and transforms (the default)
  --no-simd-light   lights the vertices one at a time instead of four at a time
  --no-persistent   uploads the vertices the old way (one buffer map per batch) instead of the persistent mapped buffers: to compare
                    on a slow GPU/driver, run the same route once with and once without, with different --label names
  --windowed        starts in a window (the default here); edit settings.toml to change it for good
  --fresh-card      starts again from the original card (the working card in work/ keeps your progress between runs)

  --screenshots [S] also saves a picture of the window every S seconds (default 5) into logs/<run>/shots (4-6 MB each: use it for a short run)

If a picture looks wrong: press F9 in the scene (once, while it is wrong): the next 30 frames are recorded as logs/<run>/diag/frames-*.gprec (30-50 MB),
which can be replayed here with any flags, so the wrong picture can be rendered and compared on another machine. F10 saves a diagnostic bundle (the
window and the EFB pictures, counters). The summary lists both. Do not press them more than a few times: the result zip holds them.

During the scene you can press F10 once in a slow moment and once in a fast one: it saves a diagnostic bundle into the result.
