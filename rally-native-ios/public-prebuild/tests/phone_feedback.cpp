#include "app/rally_motion/phone_feedback.hpp"
#include "app/rally_motion/player_contact.hpp"

#include <array>
#include <cassert>
#include <limits>
#include <map>
#include <vector>

int main() {
    using namespace app::rally;
    std::array<uint32_t, 32> registers{};
    registers[31] = 0x220000;
    registers[16] = std::bit_cast<uint32_t>(0.04f);
    registers[26] = 0x500000;
    registers[27] = std::bit_cast<uint32_t>(0.08f);
    std::map<uint32_t, uint32_t> ram{
        {0x2020a8, 7}, {0x2201f0, 0x500000}, {0x50008c, 0x213b40}
    };
    std::vector<PlayerContact> events;
    LandingContact landing;
    auto sample = [&](uint32_t pc, uint64_t frame = 0) {
        observe_player_contact(pc, registers.data(), [&](uint32_t address) {
            const auto it = ram.find(address);
            return it == ram.end() ? 0u : it->second;
        }, [](void *context, PlayerContact contact) {
            static_cast<std::vector<PlayerContact> *>(context)->push_back(contact);
        }, &events, landing, frame);
    };

    sample(0x5d421c);
    sample(0x350d0);
    assert(events.size() == 2);
    assert(events[0].kind == PlayerContact::Kind::Wall && events[0].milliseconds == 80);
    assert(events[1].kind == PlayerContact::Kind::Car && events[1].milliseconds == 110);
    sample(0x2e478); // NPC road contact solver
    sample(0x350cc); // qualified impulse branch has not been taken
    ram[0x2020a8] = 5;
    sample(0x3521c);
    ram[0x2020a8] = 9;
    sample(0x350d0);
    ram[0x2020a8] = 7;
    ram[0x50008c] = 0x213b98;
    sample(0x5d40d0);
    sample(0x3521c);
    ram[0x50008c] = 0x213b40;
    registers[16] = 0;
    registers[27] = std::bit_cast<uint32_t>(std::numeric_limits<float>::quiet_NaN());
    sample(0x3521c);
    sample(0x5d40d0);
    assert(events.size() == 2);

    ram[0x213960] = 1;
    sample(0x5d421c);
    assert(events.size() == 3 && events.back().kind == PlayerContact::Kind::Wall && events.back().strength == 0.f);
    assert(events.back().wall_mask == 1 && events.back().wall_penetration == 0.f);
    ram[0x213960] = 0;
    ram[0x213974] = 15;
    sample(0x5d4c88,1);
    ram[0x213974] = 0;
    sample(0x5d4c88,2);
    sample(0x5d4c88,2);
    sample(0x5d4c88,3);
    ram[0x500030] = std::bit_cast<uint32_t>(-.08f);
    ram[0x213974] = 2;
    sample(0x5d4c88,4);
    sample(0x5d4c88,4);
    sample(0x5d4c88,5);
    assert(events.size() == 4 && events.back().kind == PlayerContact::Kind::Landing && events.back().strength == .08f);
    ram[0x213974] = 0;
    sample(0x5d4c88,6);
    sample(0x5d4c88,7);
    ram[0x213974] = 8;
    sample(0x5d4c88,9); // missing sample must not trigger a fabricated landing
    assert(events.size() == 4);

    LandingContact shallow;
    assert(shallow.sample(1,true,0.f) == 0.f);
    for (unsigned frame=2; frame<=8; ++frame)
        assert(shallow.sample(frame,false,-.015f) == 0.f);
    assert(shallow.sample(9,true,-.019f) == .019f);
    assert(shallow.sample(10,false,0.f) == 0.f);
    assert(shallow.sample(11,true,-.019f) == 0.f);

    // Video may skip a counter even though the physics update continues.
    LandingContact skipped_video;
    assert(!skipped_video.sample(100,true,0.f));
    assert(!skipped_video.sample(101,false,-.018f));
    assert(!skipped_video.sample(102,false,-.021f));
    assert(!skipped_video.sample(104,false,-.024f));
    assert(!skipped_video.sample(104,false,-.027f));
    assert(!skipped_video.sample(105,false,-.030f));
    assert(skipped_video.sample(107,true,-.034f) == .034f);
    assert(!skipped_video.sample(107,true,-.034f));

    LandingContact two_updates;
    assert(!two_updates.sample(10,true,0.f));
    assert(!two_updates.sample(11,false,-.03f));
    assert(!two_updates.sample(12,false,-.04f));
    assert(two_updates.sample(12,true,-.04f) == .04f);
    assert(!two_updates.sample(12,true,-.04f));
    assert(!two_updates.sample(13,false,-.03f));
    assert(!two_updates.sample(14,false,-.04f));
    assert(!two_updates.sample(17,true,-.05f)); // long observation gap

    ContactOnset onset;
    assert(onset.new_impact(PlayerContact::Kind::Wall, 0, 0.02f) > 0);
    assert(onset.new_impact(PlayerContact::Kind::Wall, 0, 0.02f) == 0);
    assert(onset.new_impact(PlayerContact::Kind::Wall, 1, 0.03f) == 0);
    assert(onset.new_impact(PlayerContact::Kind::Car, 2, 0.03f) > 0);
    assert(onset.new_impact(PlayerContact::Kind::Wall, 4, 0.04f) > 0);

    ContactOnset sustained_car;
    assert(sustained_car.new_impact(PlayerContact::Kind::Car, 10, .04f) > 0.f);
    for (uint64_t frame = 11; frame <= 16; ++frame)
        assert(sustained_car.new_impact(PlayerContact::Kind::Car, frame, .003f) == 0.f);
    assert(sustained_car.new_impact(PlayerContact::Kind::Car, 17, .027f) > 0.f);
    assert(sustained_car.new_impact(PlayerContact::Kind::Car, 17, .09f) == 0.f);
    assert(sustained_car.new_impact(PlayerContact::Kind::Car, 18, .06f) == 0.f);

    ContactOnset scrape;
    assert(scrape.new_impact(PlayerContact::Kind::Wall,1,0.f) > 0);
    for (unsigned frame=2; frame<=19; ++frame)
        assert(scrape.new_impact(PlayerContact::Kind::Wall,frame,0.f) ==
               ((frame-1)%6 == 0 ? .28f : 0.f));

    ContactOnset growing_wall;
    assert(growing_wall.new_impact(PlayerContact::Kind::Wall,2418,.0213159f) > 0);
    assert(growing_wall.new_impact(PlayerContact::Kind::Wall,2419,.0997202f) == 0);
    assert(growing_wall.new_impact(PlayerContact::Kind::Wall,2420,.137093f) == 1.f);
    assert(growing_wall.new_impact(PlayerContact::Kind::Wall,2421,.136199f) == 0);
    assert(growing_wall.new_impact(PlayerContact::Kind::Wall,2422,.109247f) == 0);

    PhoneFeedback feedback;
    feedback.drive(0, 0x7f);
    assert(feedback.take(0).milliseconds == 0);
    feedback.drive(1, 0x90);
    auto road = feedback.take(1);
    assert(!road.collision && road.milliseconds == 80 && road.strength == .25f + .75f * 16.f / 31.f);
    feedback.drive(10'000'000, 0x91);
    assert(feedback.take(10'000'000).milliseconds == 0);
    feedback.drive(90'000'000, 0x91);
    assert(feedback.take(90'000'000).milliseconds == 0);
    feedback.drive(91'000'000, 0xdf);
    feedback.impact(92'000'000, 0.8f, 110);
    auto collision = feedback.take(92'000'000);
    assert(collision.collision && collision.milliseconds == 110 && collision.strength == 0.8f);
    feedback.drive(180'000'000, 0x9f);
    assert(feedback.take(180'000'000).milliseconds == 0);
    feedback.drive(260'000'000, 0xff);
    feedback.drive(261'000'000, 0x9f);
    road = feedback.take(261'000'000);
    assert(!road.collision && road.milliseconds == 80 && road.strength == 1.f);
    // A wall impact has the same duration as road torque; event type must
    // survive the selection of the winning pulse.
    feedback.impact(262'000'000, 0.9f, 80);
    const auto wall = feedback.take(262'000'000);
    feedback.impact(264'000'000, 1.f, 80);
    feedback.impact(264'000'000, .65f, 110, true);
    feedback.impact(264'000'000, 1.f, 80);
    const auto touchdown = feedback.take(264'000'000);
    assert(touchdown.collision && touchdown.landing && touchdown.milliseconds == 110);
    assert(wall.collision && wall.milliseconds == 80 && wall.strength == 0.9f &&
           wall.wall_board_ns == 262'000'000);

    PhoneFeedback concurrent;
    constexpr uint64_t ms = 1'000'000;
    concurrent.impact(0, .70f, 110, true);
    concurrent.impact(0, .57f, 110, false, true);
    assert(concurrent.take(0).landing);
    assert(!concurrent.take(60 * ms).milliseconds);
    concurrent.impact(80 * ms, .85f, 110, false, true);
    assert(!concurrent.take(109 * ms).milliseconds);
    concurrent.impact(110 * ms, 1.f, 80);
    const auto car = concurrent.take(110 * ms);
    assert(car.car && car.collision && !car.landing && car.strength == .85f);
    assert(!concurrent.take(111 * ms).milliseconds);
}
