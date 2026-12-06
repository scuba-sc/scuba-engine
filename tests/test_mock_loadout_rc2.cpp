#include "check.h"
#include "hostd/mock_game/common.h"
#include "hostd/mock_game/services.h"
#include "hostd/mock_game/mock_game.h"
#include "sco/app.h"
#include "sco/caps.h"
#include "sco/host.h"
#include "sc_loadout.h"
#include <cstring>
#include <vector>

namespace mg = scuba::hostd::mock_game;

namespace {

constexpr char kAsyncCapability[] = "game.loadout.async";

void CheckLegacyJob(const sc_loadout_v1_2& table, void (*tick)(), sco_plugin* owner, const std::string& name) {
    sc_loadout_item item{};
    item.slot = SC_LOADOUT_SLOT_HEAD;
    std::strcpy(item.item_class, name.c_str());
    sc_loadout_request req{sizeof(req), 1, sizeof(item), 0, &item};
    uint64_t id = 0;
    CHECK(table.submit(owner, &req, &id) == SCO_OK && id);
    std::strcpy(item.item_class, "changed");
    sc_loadout_job_report report{};
    report.size = sizeof(report);
    CHECK(table.status(owner, id, &report) == SCO_OK && report.state == SC_LOADOUT_JOB_PENDING && !report.completed);
    tick();
    CHECK(table.status(owner, id, &report) == SCO_OK && report.state == SC_LOADOUT_JOB_COMPLETE &&
          report.completed == 1 && report.report.applied == 1);
    CHECK(mg::EquippedItems()[SC_LOADOUT_SLOT_HEAD] == name);
    CHECK(table.cancel(owner, id) == SCO_OK);
    CHECK(table.status(owner, id, &report) == SCO_NOT_FOUND);
}

#if defined(SC_LOADOUT_VERSION_1_3)
void CheckOutfitJob(const sc_loadout_v1_2& table, void (*tick)(), const sco_api& api, sco_plugin* owner,
                    const std::string& name) {
    constexpr char kOutfitCapability[] = "game.loadout.outfit";
    const auto canSubmitOutfit = [&] { return api.has(kAsyncCapability) && api.has(kOutfitCapability); };
    sc_loadout_item items[3]{};
    items[0].slot = SC_LOADOUT_SLOT_JEWELLERY;
    items[1].slot = SC_LOADOUT_SLOT_CLOTHING_TORSO_0;
    items[2].slot = SC_LOADOUT_SLOT_TORSO;
    for (auto& item : items) std::strcpy(item.item_class, name.c_str());
    sc_loadout_request req{sizeof(req), 3, sizeof(items[0]), 0, items};

    CHECK(!api.has(kOutfitCapability) && !api.has(kAsyncCapability));
    std::vector<sco::caps::Entry> registered(sco::caps::List(nullptr, 0));
    sco::caps::List(registered.data(), registered.size());
    for (const auto& cap : registered)
        CHECK(std::strcmp(cap.name, kOutfitCapability) != 0 &&
              std::strcmp(cap.name, kAsyncCapability) != 0);
    uint64_t id = 42;
    CHECK(table.submit(owner, &req, &id) == SCO_UNAVAILABLE && id == 0);
    tick();
    CHECK(mg::EquippedItems()[SC_LOADOUT_SLOT_TORSO].empty());

    CHECK(!mg::SetCapability(kAsyncCapability, true));
    CHECK(!api.has(kOutfitCapability) && !api.has(kAsyncCapability));
    CHECK(mg::SetCapability(kOutfitCapability, true));
    const bool outfitAvailable = canSubmitOutfit();
    CHECK(outfitAvailable);
    if (!outfitAvailable) return;
    sc_loadout_request sync{sizeof(sync), 1, sizeof(items[0]), 0, items};
    sc_loadout_report syncReport{};
    syncReport.size = sizeof(syncReport);
    CHECK(table.apply(owner, &sync, &syncReport) == SCO_FAILED && syncReport.applied == 0 &&
          syncReport.slots[0].slot == SC_LOADOUT_SLOT_JEWELLERY &&
          syncReport.slots[0].status == SC_LOADOUT_UNSUPPORTED);

    CHECK(table.submit(owner, &req, &id) == SCO_OK && id != 0);
    tick();
    sc_loadout_job_report report{};
    report.size = sizeof(report);
    CHECK(table.status(owner, id, &report) == SCO_OK && report.state == SC_LOADOUT_JOB_PENDING &&
          report.completed == 1 && report.report.slots[0].status == SC_LOADOUT_APPLIED);
    CHECK(mg::SetCapability(kOutfitCapability, false));
    CHECK(!api.has(kOutfitCapability) && !api.has(kAsyncCapability));
    tick();
    tick();
    CHECK(table.status(owner, id, &report) == SCO_OK && report.state == SC_LOADOUT_JOB_COMPLETE &&
          report.completed == 3 && report.report.applied == 2);
    CHECK(report.report.slots[0].status == SC_LOADOUT_APPLIED);
    CHECK(report.report.slots[1].slot == SC_LOADOUT_SLOT_CLOTHING_TORSO_0 &&
          report.report.slots[1].status == SC_LOADOUT_UNAVAILABLE);
    CHECK(report.report.slots[2].slot == SC_LOADOUT_SLOT_TORSO &&
          report.report.slots[2].status == SC_LOADOUT_APPLIED);
    CHECK(mg::EquippedItems()[SC_LOADOUT_SLOT_TORSO] == name);
    CHECK(table.cancel(owner, id) == SCO_OK);

    CHECK(mg::SetCapability(kOutfitCapability, true));
    CHECK(canSubmitOutfit());
    // Turning off the async capability also opts out of outfits.
    CHECK(mg::SetCapability(kAsyncCapability, false));
    CHECK(!api.has(kAsyncCapability) && !api.has(kOutfitCapability));
    CHECK(table.submit(owner, &req, &id) == SCO_UNAVAILABLE && id == 0);
    CheckLegacyJob(table, tick, owner, name);
}
#endif

}  // namespace

int main() {
    sco::app::Platform platform;
    platform.hostVersion = "mock loadout test";
    mg::ConfigureSelected(platform, {SC_LOADOUT_SERVICE_NAME}, false);
    const bool started = sco::app::Start(platform);
    CHECK(started);
    if (!started) return CheckExit("test_mock_loadout_rc2");

    const auto* api = sco::host::BuildApi({platform.hostVersion});
    CHECK(api);
    if (!api) {
        sco::app::Stop();
        return CheckExit("test_mock_loadout_rc2");
    }
    CHECK(!api->has(kAsyncCapability));
    const auto& def = mg::LoadoutService();
#if defined(SC_LOADOUT_VERSION_1_3)
    constexpr uint32_t version = SC_LOADOUT_VERSION_1_3;
#else
    constexpr uint32_t version = SC_LOADOUT_VERSION_1_2;
#endif
    const void* table = nullptr;
    CHECK(api->query_service(SC_LOADOUT_SERVICE_NAME, version, &table) == SCO_OK);
    const auto* t = static_cast<const sc_loadout_v1_2*>(table);
    const bool valid = t && t->size >= sizeof(*t) && t->apply && t->submit && t->status && t->cancel && def.tick;
    CHECK(valid);
    if (valid) {
        const auto& name = *mg::GetScene().items.begin();
        sco_plugin* owner = sco::host::NewPlugin("rc2_test");
        CheckLegacyJob(*t, def.tick, owner, name);
#if defined(SC_LOADOUT_VERSION_1_3)
        CheckOutfitJob(*t, def.tick, *api, owner, name);
#endif
    }
    sco::app::Stop();
    return CheckExit("test_mock_loadout_rc2");
}
