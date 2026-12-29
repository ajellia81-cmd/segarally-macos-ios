#include "app/segarally_display_preferences.h"
#include <cassert>
int main() {
    namespace prefs = app::display_preferences;
    for (int scale=0; scale<=5; ++scale) {
        app::DisplaySettings in, out;
        in.render_scale=scale;
        assert(prefs::decode(prefs::encode(in),out));
        assert(prefs::equal(in,out));
    }
    app::DisplaySettings in, out;
    auto legacy=prefs::encode(in);
    legacy.resize(legacy.find("render_scale"));
    assert(prefs::decode(legacy,out) && out.render_scale==5);
    assert(!prefs::decode(legacy+"render_scale 6\n",out));
    assert(!prefs::decode(legacy+"render_scale 2 junk\n",out));
}
