#!/usr/bin/env python3

# This script uses edtlib to generate a header file from a pickled
# edt file.
#
# Note: Do not access private (_-prefixed) identifiers from edtlib here (and
# also note that edtlib is not meant to expose the dtlib API directly).
# Instead, think of what API you need, and add it as a public documented API in
# edtlib. This will keep this script simple.

import argparse # Keep
import os
import pickle
import re
import sys
from typing import Optional # Keep Optional, remove others if not used by new code
# from pprint import pp # Remove if not used for debugging, or keep for your own debugging

sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'python-devicetree',
                                'src'))

import edtlib_logger
from devicetree import edtlib
from zpp_cpp_generation import ZppHeaderBuilder

def classify_driver(node: edtlib.Node) -> Optional[str]:
    if not node.status == "okay":
        return None

    compats_to_check = []
    if node.matching_compat:
        compats_to_check.append(node.matching_compat)
    # Also check other compats if matching_compat doesn't yield a classification
    compats_to_check.extend(c for c in node.compats if c not in compats_to_check)

    for compat_str in compats_to_check:
        compat = compat_str.lower() # Work with lowercase for matching
        if "gpio" in compat:
            return "gpio"
        if "pwm" in compat:
            return "pwm"
        if "i2c" in compat and "i2c-bus" not in compat:
            return "i2c"
        if "spi" in compat and "spi-bus" not in compat:
            return "spi"
        if ("uart" in compat or "usart" in compat) and "serial" in compat:
            return "uart"
        # Add more classifications as needed: "adc", "dac", "sensor", "can", etc.

    # Fallback to binding path (less reliable for driver type, more for binding category)
    if node.binding_path:
        path_lower = node.binding_path.lower()
        if "gpio" in path_lower: return "gpio"
        if "pwm" in path_lower: return "pwm"
        if "i2c" in path_lower: return "i2c"
        if "spi" in path_lower: return "spi"
        if "uart" in path_lower: return "uart"

    return "unknown"


# --- Start of new/modified helper functions and classes ---

def _generate_gpio_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    dt_spec_prop_name = None
    potential_gpio_props = ["gpios", "led-gpios", "reset-gpios", "irq-gpios", "input-gpios", "output-gpios"]
    for p_name in potential_gpio_props:
        if p_name in node.props and node.props[p_name].type == "phandle-array":
            dt_spec_prop_name = p_name
            break
    if dt_spec_prop_name:
        return f"inline static const struct gpio_dt_spec dt_spec = GPIO_DT_SPEC_GET({str2ident(label_str).upper()}_NODE, {dt_spec_prop_name});", dt_spec_prop_name
    return f"// INFO: No standard GPIO property found for dt_spec in {label_str}", None

def _generate_pwm_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    if "pwms" in node.props and node.props["pwms"].type == "phandle-array":
        return f"inline static const struct pwm_dt_spec dt_spec = PWM_DT_SPEC_GET({str2ident(label_str).upper()}_NODE, pwms);", "pwms"
    return f"// INFO: No 'pwms' property found for dt_spec in {label_str}", None

def _generate_i2c_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    # I2C_DT_SPEC_GET takes the node itself if it's an I2C device.
    # No specific property name is consumed here for dt_spec_prop_name in the same way as GPIOs/PWMs.
    return f"inline static const struct i2c_dt_spec dt_spec = I2C_DT_SPEC_GET({str2ident(label_str).upper()}_NODE);", None

def _generate_spi_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    op_val = "0"  # Default SPI operation
    delay_val = "0"  # Default CS delay
    # TODO: More complex logic might be needed to get op_val and delay_val from node properties
    return f"inline static const struct spi_dt_spec dt_spec = SPI_DT_SPEC_GET({str2ident(label_str).upper()}_NODE, {op_val}, {delay_val});", None

def _generate_uart_device_ptr(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    # UARTs typically use DEVICE_DT_GET, not a specific _DT_SPEC for the device instance itself.
    return f"inline static const struct device * const device_ptr = DEVICE_DT_GET({str2ident(label_str).upper()}_NODE);", None

DT_SPEC_HANDLERS = {
    "gpio": _generate_gpio_dt_spec,
    "pwm": _generate_pwm_dt_spec,
    "i2c": _generate_i2c_dt_spec,
    "spi": _generate_spi_dt_spec,
    "uart": _generate_uart_device_ptr, # Special case, not a 'dt_spec' but similar role
}


def main():
    args = parse_args()
    edtlib_logger.setup_edtlib_logging()

    try:
        with open(args.edt_pickle, 'rb') as f:
            edt = pickle.load(f)
    except FileNotFoundError:
        sys.stderr.write(f"Error: Pickle file not found at {args.edt_pickle}\n")
        sys.exit(1)
    except Exception as e:
        sys.stderr.write(f"Error loading pickle file: {e}\n")
        sys.exit(1)

    header_builder = ZppHeaderBuilder(edt, classify_driver, DT_SPEC_HANDLERS)
    header_builder.add_top_comments()
    header_builder.add_includes()
    header_builder.add_dt_nodelabel_macros()
    header_builder.add_namespace_open()

    sorted_labels = sorted(edt.label2node.keys())
    for label in sorted_labels:
        node = edt.label2node[label]
        if node.status == "okay":
            header_builder.add_struct(node, label)
            
    header_builder.add_namespace_close()

    try:
        with open(args.header_out, "w", encoding="utf-8") as header_file:
            header_file.write(header_builder.render())
        sys.stdout.write(f"Generated C++ devicetree definitions in {args.header_out}\n")
    except IOError as e:
        sys.stderr.write(f"Error writing to header file {args.header_out}: {e}\n")
        sys.exit(1)
    except Exception as e: # Catch any other unexpected error during render or write
        sys.stderr.write(f"An unexpected error occurred during final output: {e}\n")
        sys.exit(1)

def parse_args() -> argparse.Namespace:
    # Returns parsed command-line arguments

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--header-out", required=True,
                        help="path to write header to")
    parser.add_argument("--edt-pickle",
                        help="path to read pickled edtlib.EDT object from")

    return parser.parse_args()




if __name__ == "__main__":
    main()
