# team/materialize: the compile/distribute/install engine for team declarations.
#
# The only public gate is api. Every external consumer imports it rather than
# reaching into internal paths, so how the internal subdirectories are arranged
# is this engine's own business; the gate's signature staying stable is the whole
# point of this package — coupling lives in the contract, not in file paths.
