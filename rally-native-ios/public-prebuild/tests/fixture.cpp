#include "motion.hpp"
#include "app/rally_motion/display_pacing.hpp"
#include <cassert>
#include <cstdio>
#include <set>
int main() {
    using app::rally::DisplayPacing;
    DisplayPacing pacing;
    constexpr uint64_t epoch = 1'000'000'000;
    pacing.seed(epoch, epoch + DisplayPacing::period);
    auto target = epoch + DisplayPacing::period;
    auto last_target = epoch;
    for (unsigned i = 0; i < 1200; ++i) {
        // A late run-loop pass can expose the next compositor timestamp.
        pacing.sync(target + (i % 11 == 0 ? DisplayPacing::period : 0));
        assert(pacing.target() == target);
        assert(pacing.due() == target - DisplayPacing::lead);
        const auto next_target = pacing.take(pacing.due());
        assert(next_target > last_target);
        last_target = next_target;
        target += DisplayPacing::period;
    }
    assert(pacing.take(target + 3 * DisplayPacing::period + 1) ==
           target + 3 * DisplayPacing::period);
    pacing.reset();
    pacing.seed(epoch,0);
    assert(pacing.due() == epoch);

    using namespace motion;
    unsigned pictures=0;
    uint64_t last=0;
    std::set<uint64_t> sim;
    for(unsigned id=0;id<1200;++id) {
        const double display=id/120.;
        const uint64_t tick=static_cast<uint64_t>(display*hz);
        sim.insert(tick);
        if(!tick) continue;
        Snapshot a{tick-1,0,(tick-1)/hz,{}},b{tick,0,tick/hz,{}};
        auto s=sample(a,b,display);
        assert(s && s->display_time==display && s->older+1==s->newer);
        assert(s->newer>=last && s->fraction>=0 && s->fraction<1);
        assert(std::abs((a.simulation_time+s->fraction/hz)-(display-1/hz))<1e-12);
        last=s->newer; ++pictures;
        b.scene=1;
        assert(!sample(a,b,display));
    }
    assert(sim.size()==575 && last==574 && pictures==1197);
    Matrix a{1,0,0,0,1,0,0,0,1,0,1,2},b=a;
    b[9]=4;
    assert(interpolate(a,b,0.25f)[9]==1);
    b[0]=0;
    assert(interpolate(a,b,0.25f)==b);
    Object x{1,2,a};
    assert(unique({x},x)==0);
    assert(!unique({x,x},x));
    Snapshot prev{0,0,0,{}}, next{1,0,1/hz,{}};
    for(unsigned id=0;id<4;++id) {
        prev.objects.push_back({id,0,a});
        next.objects.push_back({id,0,a});
        next.objects.back().matrix[9]=id==3 ? 20.f : 2.f;
    }
    const Shift expected{2,0,0};
    assert(camera_shift(prev,next)==expected);
    next.objects[1].matrix[9]=10;
    assert(!camera_shift(prev,next));
    std::puts("1200 display slots, 575 source frames including frame zero, 1197 interpolatable slots; timestamps, frame IDs, phase, cuts and duplicate IDs passed");
}
