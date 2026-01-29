# ------------------------------------------------------------------------
#   Common data types used by various functions
# ------------------------------------------------------------------------

from dataclasses import dataclass, field

@dataclass
class ray:
    p: list[float] = field(default_factory=list)
    v: list[float] = field(default_factory=list)

    def apply(self, t:float):
        self.p[0] += t * self.v[0]
        self.p[1] += t * self.v[1]

    def move(self, t:float):
        r = ray(self.p, self.v)
        r.apply(t)
        return r
    
    def at_time(self, t:float):
        return [self.p[0] + t * self.v[0], self.p[1] + t * self.v[1]]