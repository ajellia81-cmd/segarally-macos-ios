#include "arcade_motion.hpp"
#include <cassert>
#include <cstdio>
static auto snapshot(float dx,unsigned base=0) {
    auto s=std::make_unique<rt::Geo::MotionSnapshot>();
    s->start=base*4;
    s->words[base]=0x0fu<<23;
    for(unsigned i=0;i<4;++i)
        s->objects.push_back({base+i+1,1,0,0,i,1,0,{1,0,0,0,1,0,0,0,1,dx,0,0}});
    return s;
}
int main(){
    std::array<uint32_t,0x8000> words{};
    auto geo=std::make_unique<rt::Geo>(std::vector<uint8_t>(8),std::vector<uint8_t>(8),words.data());
    app::ArcadeMotion m;
    m.push(1,snapshot(0)); assert(!m.picture(*geo,.5));
    m.push(2,snapshot(2)); assert(m.picture(*geo,.5));
    m.push(3,snapshot(30)); assert(!m.picture(*geo,.5));
    m.push(5,snapshot(31)); assert(!m.picture(*geo,.5));
    m.clear(); assert(!m.picture(*geo,.5));
    using M=app::ArcadeMotion;
    const auto state=[&] { return m.diagnostic() & 15; };
    m.push(1,snapshot(0)); assert(state()==M::Warmup);
    m.push(2,snapshot(2,0x4000)); assert(state()==M::Ready && m.picture(*geo,.5));
    assert(((m.diagnostic() >> 14) & 1023)==4);
    assert(!m.picture(*geo,1) && state()==M::InvalidPhase);
    m.push(3,snapshot(30)); assert(state()==M::CameraJump && !m.picture(*geo,.5));
    auto mismatch=snapshot(31,0x4000);
    for(auto &object:mismatch->objects) object.model+=100;
    m.push(4,std::move(mismatch)); assert(state()==M::TooFewMatches && !m.picture(*geo,.5));
    m.push(5,nullptr); assert(state()==M::NoCapture);
    m.clear(M::FilteredScene); assert(state()==M::FilteredScene);
    m.push(1,snapshot(0));
    auto shifted=snapshot(2,0x4000);
    for(auto &object:shifted->objects) object.slot+=20;
    m.push(2,std::move(shifted)); assert(state()==M::Ready);
    m.clear();
    auto duplicate=snapshot(0);
    auto duplicate_next=snapshot(1);
    for(auto *s:{duplicate.get(),duplicate_next.get()}) for(auto &o:s->objects) o.model=17;
    for(auto &o:duplicate_next->objects) o.slot+=30;
    m.push(1,std::move(duplicate));m.push(2,std::move(duplicate_next));
    assert(state()==M::TooFewMatches);
    m.clear();
    auto wide_a=snapshot(0), wide_b=snapshot(0);
    for(unsigned i=4;i<9;++i) {
        wide_a->objects.push_back(wide_a->objects[0]);
        wide_b->objects.push_back(wide_b->objects[0]);
        for(auto *s:{wide_a.get(),wide_b.get()}) {
            s->objects.back().slot=i+1;s->objects.back().model=i;
        }
    }
    for(unsigned i=0;i<9;++i) wide_b->objects[i].matrix[9]=2.f+(int(i)-4)*.07f;
    m.push(1,std::move(wide_a));m.push(2,std::move(wide_b));
    assert(state()==M::Ready);
    m.clear();
    auto turn=snapshot(0), continued=snapshot(0);
    for(unsigned i=0;i<4;++i) continued->objects[i].matrix[9]=1.f+i*.45f;
    m.push(1,std::move(turn)); m.push(2,std::move(continued));
    assert(state()==M::PartialLocal && m.picture(*geo,.3) && state()==M::PartialLocal);
    m.clear();
    auto jump=snapshot(0), after_jump=snapshot(0);
    for(unsigned i=0;i<4;++i) after_jump->objects[i].matrix[9]=20.f+i*.45f;
    m.push(1,std::move(jump)); m.push(2,std::move(after_jump));
    assert(state()==M::NoCameraConsensus && !m.picture(*geo,.3));
    m.clear();
    auto rotate=snapshot(1);
    for(auto& o:rotate->objects) o.matrix[0]=.5f;
    m.push(1,snapshot(0)); m.push(2,std::move(rotate));
    assert(state()==M::RotationCut && !m.picture(*geo,.3));
    m.clear();
    m.push(1,snapshot(0)); m.push(2,snapshot(0));
    assert(!m.picture(*geo,.3)); // no falsely counted interpolated redraw
    const auto sparse_scene=[](unsigned replacement,float shift) {
        auto scene=std::make_unique<rt::Geo::MotionSnapshot>();
        scene->words[0]=0x0fu<<23;
        for(unsigned i=0;i<160;++i)
            scene->objects.push_back({i+1,1,0,0,i<28 ? i : i+replacement,1,0,
                {1,0,0,0,1,0,0,0,1,shift,0,0}});
        return scene;
    };
    m.clear();
    m.push(1,sparse_scene(0,0)); m.push(2,sparse_scene(1000,2));
    assert(state()==M::Ready && m.picture(*geo,.5));
    m.push(3,sparse_scene(2000,22));
    assert(state()==M::CameraJump && !m.picture(*geo,.5));
    auto scattered=sparse_scene(3000,22);
    for(unsigned i=0;i<28;++i) scattered->objects[i].matrix[9]+=.5f*i;
    m.push(4,std::move(scattered));
    assert(state()==M::NoCameraConsensus && !m.picture(*geo,.5));
    m.clear();
    auto sparse_turn=sparse_scene(1000,2);
    for(unsigned i=0;i<28;++i) sparse_turn->objects[i].matrix[9]+=.02f*i;
    m.push(1,sparse_scene(0,0)); m.push(2,std::move(sparse_turn));
    assert(state()==M::Ready && m.picture(*geo,.5));
    m.clear();
    auto local_sparse=sparse_scene(1000,2);
    for(unsigned i=0;i<28;++i) local_sparse->objects[i].matrix[9]+=.2f*i;
    m.push(1,sparse_scene(0,0)); m.push(2,std::move(local_sparse));
    assert(state()==M::PartialLocal && m.picture(*geo,.5));
    std::puts("Pairing: continuity, cut, skipped tick, reset, relocation and status passed");
}
