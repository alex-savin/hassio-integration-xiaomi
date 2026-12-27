"""What the error codes of Roborock vacuums mean, and what to do about them."""

from __future__ import annotations

from typing import Any, Dict, Tuple

from .helpers import status_object

ERRORS: Dict[int, Tuple[str, str]] = {
    1: ("The laser sensor is blocked", "Check that its cap turns freely."),
    2: ("The bumper is stuck", "Tap it a few times to free it."),
    3: ("A wheel hangs in the air", "Put the robot on level floor."),
    4: ("The cliff sensors are dirty", "Wipe the sensors at the bottom."),
    5: ("The main brush is stuck", "Turn the robot over and clear the brush."),
    6: ("The side brush is stuck", "Turn the robot over and clear the brush."),
    7: ("A wheel is stuck", "Turn the robot over and clear the wheels."),
    8: ("The robot is stuck", "Clear the space around it."),
    9: ("The dust bin is missing", "Put the bin and its filter back in."),
    10: ("The filter is blocked", "Clean the filter and let it dry."),
    11: ("There is a magnetic field", "Move the robot away from magnetic strips."),
    12: ("The battery is empty", "Put the robot on its dock."),
    13: ("The robot doesn't charge", "Wipe the contacts of the robot and the dock."),
    14: ("The battery has a problem", "Restart the robot."),
    15: ("The wall sensor is dirty", "Wipe the sensor at the side."),
    16: ("The robot is tilted", "Put it on level floor."),
    17: ("The side brush has a problem", "Restart the robot."),
    18: ("The fan has a problem", "Restart the robot."),
    19: ("The dock has no power", "Check its power cable."),
    21: ("The laser sensor is covered", "Remove what presses on its cap."),
    22: ("The dock contacts are dirty", "Wipe the contacts of the robot and the dock."),
    23: ("The dock contacts are dirty", "Wipe the contacts of the robot and the dock."),
    24: ("The robot is in a no-go zone", "Move it out of the zone."),
}


def describe_error(device: Dict[str, Any]) -> Tuple[str, str] | None:
    """Return the vacuum's current error and what to do, if it has one."""
    code = status_object(device).get("error_code")
    if code:
        return ERRORS.get(
            code, (f"Error {code}", "The Xiaomi Home app can tell you more.")
        )
    if device.get("state") == "error":
        return "The robot has a problem", "The Xiaomi Home app can tell you more."
    return None
