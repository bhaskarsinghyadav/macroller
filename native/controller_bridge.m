#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>
#import <GameController/GameController.h>

#include <stdint.h>

typedef struct {
    float left_x;
    float left_y;
    float right_x;
    float right_y;
    uint32_t buttons;
} MCControllerState;

enum {
    MC_BUTTON_A = 1 << 0,
    MC_BUTTON_B = 1 << 1,
    MC_BUTTON_X = 1 << 2,
    MC_BUTTON_Y = 1 << 3,
    MC_LEFT_BUMPER = 1 << 4,
    MC_RIGHT_BUMPER = 1 << 5,
    MC_MENU = 1 << 6,
    MC_DPAD_UP = 1 << 7,
    MC_DPAD_DOWN = 1 << 8,
    MC_DPAD_LEFT = 1 << 9,
    MC_DPAD_RIGHT = 1 << 10
};

int32_t mc_initialize(void) {
    if (@available(macOS 11.3, *)) {
        [GCController setShouldMonitorBackgroundEvents:YES];
    }
    [GCController startWirelessControllerDiscoveryWithCompletionHandler:nil];
    return 1;
}

void mc_stop_discovery(void) {
    [GCController stopWirelessControllerDiscovery];
}

int32_t mc_poll(MCControllerState *state) {
    if (state == NULL) {
        return 0;
    }
    *state = (MCControllerState){0};

    for (GCController *controller in [GCController controllers]) {
        GCExtendedGamepad *gamepad = controller.extendedGamepad;
        if (gamepad == nil) {
            continue;
        }

        state->left_x = gamepad.leftThumbstick.xAxis.value;
        state->left_y = gamepad.leftThumbstick.yAxis.value;
        state->right_x = gamepad.rightThumbstick.xAxis.value;
        state->right_y = gamepad.rightThumbstick.yAxis.value;

        if (gamepad.buttonA.isPressed) state->buttons |= MC_BUTTON_A;
        if (gamepad.buttonB.isPressed) state->buttons |= MC_BUTTON_B;
        if (gamepad.buttonX.isPressed) state->buttons |= MC_BUTTON_X;
        if (gamepad.buttonY.isPressed) state->buttons |= MC_BUTTON_Y;
        if (gamepad.leftShoulder.isPressed) state->buttons |= MC_LEFT_BUMPER;
        if (gamepad.rightShoulder.isPressed) state->buttons |= MC_RIGHT_BUMPER;
        if (gamepad.buttonMenu.isPressed) state->buttons |= MC_MENU;
        if (gamepad.dpad.up.isPressed) state->buttons |= MC_DPAD_UP;
        if (gamepad.dpad.down.isPressed) state->buttons |= MC_DPAD_DOWN;
        if (gamepad.dpad.left.isPressed) state->buttons |= MC_DPAD_LEFT;
        if (gamepad.dpad.right.isPressed) state->buttons |= MC_DPAD_RIGHT;
        return 1;
    }
    return 0;
}

void mc_key(uint16_t key_code, int32_t down) {
    CGEventRef event = CGEventCreateKeyboardEvent(NULL, (CGKeyCode)key_code, down != 0);
    if (event == NULL) {
        return;
    }
    CGEventPost(kCGHIDEventTap, event);
    CFRelease(event);
}

void mc_mouse_move(int32_t delta_x, int32_t delta_y) {
    CGEventRef current_event = CGEventCreate(NULL);
    if (current_event == NULL) {
        return;
    }
    CGPoint current = CGEventGetLocation(current_event);
    CFRelease(current_event);

    CGPoint destination = CGPointMake(current.x + delta_x, current.y + delta_y);
    CGEventRef event = CGEventCreateMouseEvent(
        NULL, kCGEventMouseMoved, destination, kCGMouseButtonLeft);
    if (event == NULL) {
        return;
    }
    CGEventPost(kCGHIDEventTap, event);
    CFRelease(event);
}
