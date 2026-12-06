// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "ui/ui_frame.h"
#include <optional>

// In the Chat fixture, Message is the bottommost framed control: the button beside it
// uses Button color, and the room picker and history are above it. The default ImGui
// style paints these unrounded frames as four same-color vertices in corner order.
inline std::optional<ImVec2> FindChatMessageInput(const scuba::render::UiFrame& frame) {
    const ImU32 color = ImGui::GetColorU32(ImGuiCol_FrameBg);
    std::optional<ImVec2> point;
    for (const ImDrawList* list : frame.lists) {
        const auto& vertices = list->VtxBuffer;
        for (int i = 0; i + 3 < vertices.Size; ++i) {
            const auto* quad = &vertices[i];
            if (quad[0].col != color || quad[1].col != color || quad[2].col != color || quad[3].col != color)
                continue;
            const auto [left, top] = quad[0].pos;
            const auto [right, bottom] = quad[2].pos;
            if (right <= left || bottom <= top || quad[1].pos.x != right || quad[1].pos.y != top ||
                quad[3].pos.x != left || quad[3].pos.y != bottom)
                continue;
            const ImVec2 center{(left + right) * .5f, (top + bottom) * .5f};
            if (!point || center.y > point->y) point = center;
        }
    }
    return point;
}
