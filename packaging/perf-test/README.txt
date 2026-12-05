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
  --gpu-light       EXPERIMENTAL: the lighting of the vertices is done by the graphics card (the vertex shader) instead of the processor. Compare
                    fps and the CPU use with a plain run (different --label), and look at the pictures: characters in shadow, spotlights, shiny
                    (specular) surfaces and anything lit may look slightly different; tell me what you see
  --no-simd-light   lights the vertices one at a time instead of four at a time
  --no-persistent   uploads the vertices the old way (one buffer map per batch) instead of the persistent mapped buffers: to compare
                    on a slow GPU/driver, run the same route once with and once without, with different --label names
  --windowed        starts in a window (the default here); edit settings.toml to change it for good
  --fresh-card      starts again from the original card (the working card in work/ keeps your progress between runs)

During the scene you can press F10 once in a slow moment and once in a fast one: it saves a diagnostic bundle into the result.
