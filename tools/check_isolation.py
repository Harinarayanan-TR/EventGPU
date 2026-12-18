"""Read only synthetic paths inside the mount namespace."""
from pathlib import Path
import os
import resource
assert not Path('/home').exists()
assert not Path('/dev/dri').exists()
assert not Path('/sys/class/power_supply').exists()
assert not os.access('/src', os.W_OK)
assert not os.access('/src/.git', os.W_OK)
assert resource.getrlimit(resource.RLIMIT_AS)[0] <= 256*1024**2
assert os.nice(0) == 19
print('Isolated child: no host home, no GPU nodes, read-only source, 256 MiB address limit.')
