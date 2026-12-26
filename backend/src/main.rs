use std::collections::HashSet;
use std::io::{self, BufRead};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

const A: u32 = 1 << 0;
const B: u32 = 1 << 1;
const X: u32 = 1 << 2;
const Y: u32 = 1 << 3;
const LEFT_BUMPER: u32 = 1 << 4;
const RIGHT_BUMPER: u32 = 1 << 5;
const MENU: u32 = 1 << 6;
const DPAD_UP: u32 = 1 << 7;
const DPAD_DOWN: u32 = 1 << 8;
const DPAD_LEFT: u32 = 1 << 9;
const DPAD_RIGHT: u32 = 1 << 10;

#[repr(C)]
#[derive(Default)]
struct ControllerState {
    left_x: f32,
    left_y: f32,
    right_x: f32,
    right_y: f32,
    buttons: u32,
}

#[link(name = "controller_bridge", kind = "static")]
extern "C" {
    fn mc_initialize() -> i32;
    fn mc_stop_discovery();
    fn mc_poll(state: *mut ControllerState) -> i32;
    fn mc_key(key_code: u16, down: i32);
    fn mc_mouse_move(delta_x: i32, delta_y: i32);
}

#[derive(Clone, Copy)]
struct Config {
    sensitivity: f32,
    deadzone: f32,
    pointer_scale: f32,
    response_curve: f32,
    movement_threshold: f32,
}

fn parse_config(line: &str) -> Option<Config> {
    let fields: Vec<&str> = line.split_whitespace().collect();
    if fields.len() != 6 {
        return None;
    }
    let values: Result<Vec<f32>, _> = fields[..5].iter().map(|v| v.parse::<f32>()).collect();
    let values = values.ok()?;
    let pro_mode = match fields[5] {
        "0" => false,
        "1" => true,
        _ => return None,
    };
    let (sensitivity_range, deadzone_range, pointer_range) = if pro_mode {
        ((0.5, 5.0), (0.05, 0.5), (200.0, 2400.0))
    } else {
        ((0.9, 1.8), (0.16, 0.24), (500.0, 900.0))
    };
    if !(sensitivity_range.0..=sensitivity_range.1).contains(&values[0])
        || !(deadzone_range.0..=deadzone_range.1).contains(&values[1])
        || !(pointer_range.0..=pointer_range.1).contains(&values[2])
        || !(0.5..=2.0).contains(&values[3])
        || !(0.05..=0.75).contains(&values[4])
    {
        return None;
    }
    Some(Config {
        sensitivity: values[0],
        deadzone: values[1],
        pointer_scale: values[2],
        response_curve: values[3],
        movement_threshold: values[4],
    })
}

impl Default for Config {
    fn default() -> Self {
        Self {
            sensitivity: 1.2,
            deadzone: 0.18,
            pointer_scale: 700.0,
            response_curve: 1.35,
            movement_threshold: 0.18,
        }
    }
}

fn read_config_updates(config: Arc<Mutex<Config>>, running: Arc<AtomicBool>) {
    let stdin = io::stdin();
    for line in stdin.lock().lines() {
        let line = match line {
            Ok(line) => line,
            Err(error) => {
                eprintln!("Could not read settings: {}", error);
                break;
            }
        };
        if line.trim() == "quit" {
            running.store(false, Ordering::Relaxed);
            break;
        }

        let Some(next_config) = parse_config(&line) else {
            eprintln!("Invalid settings; expected sensitivity deadzone pointer-scale.");
            continue;
        };
        match config.lock() {
            Ok(mut current) => {
                *current = next_config;
            }
            Err(_) => {
                eprintln!("Settings lock was poisoned; stopping the backend.");
                running.store(false, Ordering::Relaxed);
                break;
            }
        }
    }
    running.store(false, Ordering::Relaxed);
}

fn shape_axis(value: f32, deadzone: f32, response_curve: f32) -> f32 {
    let magnitude = value.abs();
    if magnitude <= deadzone {
        0.0
    } else {
        value.signum()
            * (((magnitude - deadzone) / (1.0 - deadzone))
                .min(1.0)
                .powf(response_curve))
    }
}

fn desired_keys(state: &ControllerState, config: Config) -> HashSet<u16> {
    let mut keys = HashSet::new();
    let left_x = shape_axis(state.left_x, config.deadzone, config.response_curve);
    let left_y = shape_axis(state.left_y, config.deadzone, config.response_curve);
    if left_y > config.movement_threshold {
        keys.insert(13); // W
    }
    if left_x < -config.movement_threshold {
        keys.insert(0); // A
    }
    if left_y < -config.movement_threshold {
        keys.insert(1); // S
    }
    if left_x > config.movement_threshold {
        keys.insert(2); // D
    }

    for (button, key_code) in [
        (A, 49),            // Space
        (B, 14),            // E
        (X, 15),            // R
        (Y, 12),            // Q
        (LEFT_BUMPER, 56),  // Left Shift
        (RIGHT_BUMPER, 59), // Left Control
        (MENU, 53),         // Escape
        (DPAD_UP, 126),
        (DPAD_DOWN, 125),
        (DPAD_LEFT, 123),
        (DPAD_RIGHT, 124),
    ] {
        if state.buttons & button != 0 {
            keys.insert(key_code);
        }
    }
    keys
}

fn release_keys(pressed: &mut HashSet<u16>) {
    for key in pressed.drain() {
        unsafe { mc_key(key, 0) };
    }
}

fn main() {
    if unsafe { mc_initialize() } == 0 {
        eprintln!("Could not initialize the macOS controller bridge.");
        std::process::exit(1);
    }

    let config = Arc::new(Mutex::new(Config::default()));
    let running = Arc::new(AtomicBool::new(true));
    let input_config = Arc::clone(&config);
    let input_running = Arc::clone(&running);
    thread::spawn(move || read_config_updates(input_config, input_running));

    let mut connected = false;
    let mut pressed = HashSet::new();
    while running.load(Ordering::Relaxed) {
        let mut state = ControllerState::default();
        let has_controller = unsafe { mc_poll(&mut state) } != 0;
        if has_controller != connected {
            println!(
                "controller {}",
                if has_controller {
                    "connected"
                } else {
                    "disconnected"
                }
            );
            connected = has_controller;
        }

        let current_config = match config.lock() {
            Ok(config) => *config,
            Err(_) => {
                eprintln!("Settings lock was poisoned; stopping the backend.");
                break;
            }
        };

        let next_pressed = if has_controller {
            desired_keys(&state, current_config)
        } else {
            HashSet::new()
        };
        for key in pressed.difference(&next_pressed) {
            unsafe { mc_key(*key, 0) };
        }
        for key in next_pressed.difference(&pressed) {
            unsafe { mc_key(*key, 1) };
        }
        pressed = next_pressed;

        if has_controller {
            let right_x = shape_axis(
                state.right_x,
                current_config.deadzone,
                current_config.response_curve,
            );
            let right_y = shape_axis(
                state.right_y,
                current_config.deadzone,
                current_config.response_curve,
            );
            let scale = current_config.sensitivity * current_config.pointer_scale / 800.0 * 14.0;
            let delta_x = (right_x * scale).round() as i32;
            let delta_y = (-right_y * scale).round() as i32;
            if delta_x != 0 || delta_y != 0 {
                unsafe { mc_mouse_move(delta_x, delta_y) };
            }
        }
        thread::sleep(Duration::from_millis(8));
    }

    release_keys(&mut pressed);
    if connected {
        println!("controller disconnected");
    }
    unsafe { mc_stop_discovery() };
}

#[cfg(test)]
mod tests {
    use super::{
        desired_keys, parse_config, shape_axis, Config, ControllerState, A, DPAD_DOWN, DPAD_LEFT,
        DPAD_RIGHT, DPAD_UP,
    };

    #[test]
    fn config_parser_accepts_valid_settings_and_rejects_malformed_values() {
        let config = parse_config("1.2 0.18 700 1.35 0.18 0").expect("valid config");
        assert_eq!(config.sensitivity, 1.2);
        assert_eq!(config.deadzone, 0.18);
        assert_eq!(config.pointer_scale, 700.0);

        assert!(parse_config("invalid 1.2 0.18 700 1.35 0").is_none());
        assert!(parse_config("1.2 0.18 700 1.35 0.18 0 extra").is_none());
        assert!(parse_config("8.0 0.18 700 1.35 0.18 1").is_none());
        assert!(parse_config("8.0 0.18 700 1.35 0.18 0").is_none());
        let pro_config = parse_config("4.5 0.45 2200 1.8 0.65 1").expect("valid Pro mode config");
        assert_eq!(pro_config.sensitivity, 4.5);
        assert_eq!(pro_config.pointer_scale, 2200.0);
    }

    #[test]
    fn deadzone_rescales_axis_after_threshold() {
        assert_eq!(shape_axis(0.1, 0.2, 1.0), 0.0);
        assert!((shape_axis(0.6, 0.2, 1.0) - 0.5).abs() < 0.0001);
    }

    #[test]
    fn stick_and_button_map_to_keyboard_keys() {
        let state = ControllerState {
            left_x: -0.8,
            buttons: A,
            ..ControllerState::default()
        };
        let keys = desired_keys(&state, Config::default());
        assert!(keys.contains(&0)); // A
        assert!(keys.contains(&49)); // Space
    }

    #[test]
    fn simulated_stick_directions_map_to_wasd() {
        let config = Config::default();
        for (left_x, left_y, expected_key) in [
            (0.0, 1.0, 13), // W
            (-1.0, 0.0, 0), // A
            (0.0, -1.0, 1), // S
            (1.0, 0.0, 2),  // D
        ] {
            let state = ControllerState {
                left_x,
                left_y,
                ..ControllerState::default()
            };
            assert_eq!(
                desired_keys(&state, config),
                [expected_key].into_iter().collect()
            );
        }
    }

    #[test]
    fn simulated_dpad_directions_map_to_browser_arrow_keys() {
        for (button, key_code) in [
            (DPAD_UP, 126),
            (DPAD_DOWN, 125),
            (DPAD_LEFT, 123),
            (DPAD_RIGHT, 124),
        ] {
            let state = ControllerState {
                buttons: button,
                ..ControllerState::default()
            };
            assert!(desired_keys(&state, Config::default()).contains(&key_code));
        }
    }

    #[test]
    fn simulated_centered_stick_stays_inside_deadzone() {
        let state = ControllerState {
            left_x: 0.1,
            left_y: -0.1,
            ..ControllerState::default()
        };
        assert!(desired_keys(&state, Config::default()).is_empty());
    }
}
