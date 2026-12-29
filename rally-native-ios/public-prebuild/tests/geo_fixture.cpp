#include "runtime/geo.h"
#include <bit>
#include <cassert>
#include <cstdio>
int main() {
    auto words = std::make_unique<std::array<uint32_t,0x8000>>();
    auto &w = *words;
    w[0]=0x80000000u|32u*4u; // jump to word 32 with arcade address rules
    w[32]=0x0bu<<23;
    for (unsigned i=0;i<12;++i) w[33+i]=std::bit_cast<uint32_t>(i==0||i==4||i==8 ? 1.f : 0.f);
    w[45]=0x0cu<<23; w[46]=std::bit_cast<uint32_t>(2.f);
    w[49]=0x11u<<23; w[52]=0x800000u; w[53]=1;
    w[54]=0x01u<<23; w[57]=0x800000u; w[58]=1;
    w[59]=0x0fu<<23;
    auto owner=std::make_unique<rt::Geo>(std::vector<uint8_t>(64),std::vector<uint8_t>(64),w.data());
    owner->capture_motion(true);
    owner->parse(0);
    auto snap=owner->take_motion();
    assert(snap && snap->objects.size()==2);
    assert(snap->objects[0].slot==50 && snap->objects[1].slot==55);
    assert(snap->objects[0].matrix[0]==1 && snap->objects[0].matrix[9]==2);
    w[0]=0x0fu<<23;
    auto overrides=snap->objects;
    overrides[0].matrix[9]=3;
    owner->replay_motion(*snap,overrides);
    assert(w[0]==(0x0fu<<23) && snap->objects[0].matrix[9]==2);
    owner->capture_motion(false);
    owner->parse(0);
    assert(!owner->take_motion());
    std::puts("Actual arcade Geo: jump, object aliases, matrix/translation, isolated replay and OFF passed");
}
