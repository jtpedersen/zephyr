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


# List of common C++ keywords to avoid conflicts
CPP_KEYWORDS = [
    "alignas", "alignof", "and", "and_eq", "asm", "atomic_cancel", "atomic_commit", "atomic_noexcept",
    "auto", "bitand", "bitor", "bool", "break", "case", "catch", "char", "char8_t", "char16_t",
    "char32_t", "class", "compl", "concept", "const", "consteval", "constexpr", "constinit",
    "const_cast", "continue", "co_await", "co_return", "co_yield", "decltype", "default", "delete",
    "do", "double", "dynamic_cast", "else", "enum", "explicit", "export", "extern", "false",
    "float", "for", "friend", "goto", "if", "inline", "int", "long", "mutable", "namespace",
    "new", "noexcept", "not", "not_eq", "nullptr", "operator", "or", "or_eq", "private",
    "protected", "public", "reflexpr", "register", "reinterpret_cast", "requires", "return",
    "short", "signed", "sizeof", "static", "static_assert", "static_cast", "struct", "switch",
    "synchronized", "template", "this", "thread_local", "throw", "true", "try", "typedef",
    "typeid", "typename", "union", "unsigned", "using", "virtual", "void", "volatile",
    "wchar_t", "while", "xor", "xor_eq"
]

def format_property_name_for_cpp(original_prop_name: str) -> str:
    """Converts a devicetree property name to a C++ safe identifier."""
    cpp_name = str2ident(original_prop_name)
    if cpp_name in CPP_KEYWORDS:
        cpp_name = f"prop_{cpp_name}"
    return cpp_name


def cpp_value_repr(prop: edtlib.Property) -> Optional[str]:
    # Converts property value to a C++ constexpr string representation.
    prop_type = prop.type
    val = prop.val

    if prop_type == "string":
        return f'"{escape(val)}"' # Uses the existing escape function
    if prop_type == "int":
        if isinstance(val, int):
            # Basic suffixes for potentially large integers
            if val > 2147483647 or val < -2147483648: # Out of 32-bit signed
                if val >= 0: # Positive or zero
                    if val <= 4294967295: # Fits in 32-bit unsigned
                        return f"{val}U"
                    return f"{val}ULL"
                else: # Negative large
                    return f"{val}LL"
            return str(val)
        return None # Should not happen if EDT validation is correct
    if prop_type == "boolean":
        return "true" if val else "false"
    if prop_type == "array" or prop_type == "uint8-array":
        if isinstance(val, list) and all(isinstance(x, int) for x in val):
            if not val: # Empty array
                type_str = "uint8_t" if prop_type == "uint8-array" else "int"
                return f"std::array<{type_str}, 0>{{}}"
            elements = ", ".join(map(str, val))
            type_str = "uint8_t" if prop_type == "uint8-array" else "int"
            return f"std::array<{type_str}, {len(val)}>{{{elements}}}"
        return None
    if prop_type == "string-array":
        if isinstance(val, list) and all(isinstance(x, str) for x in val):
            if not val: # Empty array
                return "std::array<const char*, 0>{{}}"
            elements = ", ".join(f'"{escape(s)}"' for s in val)
            return f"std::array<const char*, {len(val)}>{{{elements}}}"
        return None
    # Other types like phandle, phandle-array, path, compound are generally
    # not represented as simple constexpr values, or are handled by dt_spec.
    return None


def generate_dt_spec_and_props(header_file, node: edtlib.Node, label_str: str, driver_type: str):
    node_macro_prefix = str2ident(label_str).upper() # Uses existing str2ident

    # Write node_dts_label if the original dts label exists
    if node.label: # node.label is the actual label string from DTS
        header_file.write(f'\tstatic constexpr auto node_dts_label = "{node.label}";\n')

    dt_spec_prop_name = None # Store the property name used for dt_spec (e.g., "gpios")

    if driver_type == "gpio":
        potential_gpio_props = ["gpios", "led-gpios", "reset-gpios", "irq-gpios", "input-gpios", "output-gpios"]
        for p_name in potential_gpio_props:
            if p_name in node.props and node.props[p_name].type == "phandle-array":
                dt_spec_prop_name = p_name
                break
        if dt_spec_prop_name:
            header_file.write(f"\tinline static const struct gpio_dt_spec dt_spec = GPIO_DT_SPEC_GET({node_macro_prefix}_NODE, {dt_spec_prop_name});\n")
        else:
            header_file.write(f"\t// INFO: No standard GPIO property found for dt_spec in {label_str}\n")

    elif driver_type == "pwm":
        if "pwms" in node.props and node.props["pwms"].type == "phandle-array":
            dt_spec_prop_name = "pwms"
            header_file.write(f"\tinline static const struct pwm_dt_spec dt_spec = PWM_DT_SPEC_GET({node_macro_prefix}_NODE, {dt_spec_prop_name});\n")
        else:
            header_file.write(f"\t// INFO: No 'pwms' property found for dt_spec in {label_str}\n")

    elif driver_type == "i2c":
        header_file.write(f"\tinline static const struct i2c_dt_spec dt_spec = I2C_DT_SPEC_GET({node_macro_prefix}_NODE);\n")
    
    elif driver_type == "spi":
        op_val = "0" # Default SPI operation
        delay_val = "0" # Default CS delay
        # More complex logic might be needed to get op_val and delay_val from node properties
        header_file.write(f"\tinline static const struct spi_dt_spec dt_spec = SPI_DT_SPEC_GET({node_macro_prefix}_NODE, {op_val}, {delay_val});\n")

    elif driver_type == "uart":
        header_file.write(f"\t// UARTs are typically accessed via DEVICE_DT_GET({node_macro_prefix}_NODE)\n")
        header_file.write(f"\tinline static const struct device * const device_ptr = DEVICE_DT_GET({node_macro_prefix}_NODE);\n")

    header_file.write("\n\t// Standard properties from devicetree node as constexpr\n")
    for prop_name, prop_obj in node.props.items():
        if prop_name == dt_spec_prop_name and prop_obj.type == "phandle-array":
            continue 
        if prop_name == "label":
            value_str = cpp_value_repr(prop_obj)
            if value_str is not None:
                # "label" is a common DTS property name, prefix it to be safe and consistent
                cpp_safe_label_prop_name = format_property_name_for_cpp("prop_label")
                header_file.write(f"\tstatic constexpr auto {cpp_safe_label_prop_name} = {value_str};\n")
            continue

        if prop_obj.type in ["phandle-array", "phandle", "phandles", "path", "compound"]:
            if prop_name not in ["reg", "interrupts"]: # Allow simple reg/interrupts if cpp_value_repr handles them
                # header_file.write(f"\t// Property '{prop_name}' of type '{prop_obj.type}' skipped for constexpr.\n")
                continue

        value_str = cpp_value_repr(prop_obj)
        if value_str is not None:
            prop_cpp_name = format_property_name_for_cpp(prop_name)
            header_file.write(f"\tstatic constexpr auto {prop_cpp_name} = {value_str};\n")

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

    try:
        with open(args.header_out, "w", encoding="utf-8") as header_file:
            header_file.write(f"// Generated by {os.path.basename(__file__)} using edtlib\n")
            header_file.write(f"// DTS input file: {edt.dts_path}\n")
            header_file.write("#pragma once\n\n")

            header_file.write("#include <zephyr/devicetree.h>\n")
            header_file.write("#include <zephyr/device.h>\n") # For struct device
            header_file.write("#include <zephyr/drivers/gpio.h>\n")
            header_file.write("#include <zephyr/drivers/pwm.h>\n")
            header_file.write("#include <zephyr/drivers/i2c.h>\n")
            header_file.write("#include <zephyr/drivers/spi.h>\n")
            header_file.write("#include <array>\n") # For std::array
            # Add other necessary headers like <zephyr/drivers/uart.h> if UARTs are handled
            header_file.write("\n")

            header_file.write("// Node identifier macros for DT_NODELABEL usage (must be outside any namespace)\n")
            # Sort for deterministic output, good for version control
            sorted_labels_for_macros = sorted(edt.label2node.keys())
            for label in sorted_labels_for_macros:
                node = edt.label2node[label]
                if node.status == "okay": # Only generate for active nodes
                    node_macro_name = str2ident(label).upper() + "_NODE"
                    header_file.write(f"#define {node_macro_name} DT_NODELABEL({label})\n")
            header_file.write("\n")

            header_file.write("namespace zpp::dt {\n\n") # User's requested namespace

            # Sort for deterministic output
            sorted_labels = sorted(edt.label2node.keys()) 

            for label in sorted_labels:
                node = edt.label2node[label]
                if node.status != "okay":
                    continue

                struct_name = str2ident(label) # Sanitize label for C++ struct name
                header_file.write(f"// Devicetree node: {node.path} (label: {label})\n")
                header_file.write(f"struct {struct_name} {{\n")

                driver_type = classify_driver(node)
                if driver_type is None: # classify_driver should return "unknown"
                    driver_type = "unknown"

                generate_dt_spec_and_props(header_file, node, label, driver_type)

                header_file.write("};\n\n")

            header_file.write("} // namespace zpp::dt\n")
            
            sys.stdout.write(f"Generated C++ devicetree definitions in {args.header_out}\n")

    except IOError as e:
        sys.stderr.write(f"Error writing to header file {args.header_out}: {e}\n")
        sys.exit(1)
    except Exception as e:
        sys.stderr.write(f"An unexpected error occurred: {e}\n")
        # For debugging, you might want to uncomment the next two lines
        # import traceback
        # traceback.print_exc()
        sys.exit(1)

def parse_args() -> argparse.Namespace:
    # Returns parsed command-line arguments

    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--header-out", required=True,
                        help="path to write header to")
    parser.add_argument("--edt-pickle",
                        help="path to read pickled edtlib.EDT object from")

    return parser.parse_args()


def str2ident(s: str) -> str:
    # Converts 's' to a form suitable for (part of) an identifier
    return re.sub('[-,.@/+]', '_', s.lower())


ESCAPE_TABLE = str.maketrans(
    {
        "\n": "\\n",
        "\r": "\\r",
        "\\": "\\\\",
        '"': '\\"',
    }
)


def escape(s: str) -> str:
    # Backslash-escapes any double quotes, backslashes, and new lines in 's'

    return s.translate(ESCAPE_TABLE)


if __name__ == "__main__":
    main()
