"""Build areas of the Bambu Lab X2D, from Bambu Studio's machine profile. They don't depend on the nozzle size."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BuildArea:
    width: float
    length: float
    height: float

    def fits(self, width: float, length: float, height: float) -> bool:
        """Whether a part of this size fits, as it stands or turned by 90 degrees."""
        stands = width <= self.width and length <= self.length
        turned = length <= self.width and width <= self.length
        return height <= self.height and (stands or turned)


DIRECT_DRIVE = BuildArea(width=256.0, length=256.0, height=261.0)
BOWDEN = BuildArea(width=235.5, length=256.0, height=256.0)  # X from 20.5 to 256
