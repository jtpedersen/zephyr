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


# --- Start of new/modified helper functions and classes ---

def _generate_gpio_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    dt_spec_prop_name = None
    potential_gpio_props = ["gpios", "led-gpios", "reset-gpios", "irq-gpios", "input-gpios", "output-gpios"]
    for p_name in potential_gpio_props:
        if p_name in node.props and node.props[p_name].type == "phandle-array":
            dt_spec_prop_name = p_name
            break
    if dt_spec_prop_name:
        return f"inline static const struct gpio_dt_spec dt_spec = GPIO_DT_SPEC_GET({node_macro_prefix}_NODE, {dt_spec_prop_name});", dt_spec_prop_name
    return f"// INFO: No standard GPIO property found for dt_spec in {label_str}", None

def _generate_pwm_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    if "pwms" in node.props and node.props["pwms"].type == "phandle-array":
        return f"inline static const struct pwm_dt_spec dt_spec = PWM_DT_SPEC_GET({node_macro_prefix}_NODE, pwms);", "pwms"
    return f"// INFO: No 'pwms' property found for dt_spec in {label_str}", None

def _generate_i2c_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    # I2C_DT_SPEC_GET takes the node itself if it's an I2C device.
    # No specific property name is consumed here for dt_spec_prop_name in the same way as GPIOs/PWMs.
    return f"inline static const struct i2c_dt_spec dt_spec = I2C_DT_SPEC_GET({node_macro_prefix}_NODE);", None

def _generate_spi_dt_spec(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    op_val = "0"  # Default SPI operation
    delay_val = "0"  # Default CS delay
    # TODO: More complex logic might be needed to get op_val and delay_val from node properties
    return f"inline static const struct spi_dt_spec dt_spec = SPI_DT_SPEC_GET({node_macro_prefix}_NODE, {op_val}, {delay_val});", None

def _generate_uart_device_ptr(node_macro_prefix: str, node: edtlib.Node, label_str: str):
    # UARTs typically use DEVICE_DT_GET, not a specific _DT_SPEC for the device instance itself.
    return f"inline static const struct device * const device_ptr = DEVICE_DT_GET({node_macro_prefix}_NODE);", None

DT_SPEC_HANDLERS = {
    "gpio": _generate_gpio_dt_spec,
    "pwm": _generate_pwm_dt_spec,
    "i2c": _generate_i2c_dt_spec,
    "spi": _generate_spi_dt_spec,
    "uart": _generate_uart_device_ptr, # Special case, not a 'dt_spec' but similar role
}

class CppStructBuilder:
    def __init__(self, struct_name: str):
        self.struct_name = struct_name
        self._lines = []
        self._current_indent_level = 1 # Default one level indent for members

    def _indent_str(self) -> str:
        return "\t" * self._current_indent_level

    def add_comment(self, text: str):
        self._lines.append(f"{self._indent_str()}// {text}")

    def add_line(self, line_content: str):
        self._lines.append(f"{self._indent_str()}{line_content}")

    def add_constexpr_auto_member(self, name: str, value_str: Optional[str]):
        if value_str is not None:
            self.add_line(f"static constexpr auto {name} = {value_str};")
    
    def add_empty_line(self):
        # Adds an empty line *within* the struct, respecting current indent for visual structure if needed,
        # but typically an empty line in the list is enough.
        self._lines.append("") # Appends an actual empty string, not an indented one.


    def render(self) -> str:
        # Remove potential trailing empty line before closing brace for cleaner output
        processed_lines = self._lines
        # Ensure there's content and the last line is just an empty string (not whitespace)
        while processed_lines and processed_lines[-1].strip() == "":
            processed_lines.pop()
        
        content = "\n".join(processed_lines)
        return f"struct {self.struct_name} {{\n{content}\n}};"


# List of common C++ keywords to avoid conflicts (remains unchanged)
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


def generate_dt_spec_and_props(builder: CppStructBuilder, node: edtlib.Node, label_str: str, driver_type: str):
    node_macro_prefix = str2ident(label_str).upper()

    # Write node_dts_label if the original dts label exists
    if node.label:
        builder.add_constexpr_auto_member("node_dts_label", f'"{node.label}"')

    dt_spec_prop_name_used = None  # Store the property name consumed by a dt_spec handler

    handler = DT_SPEC_HANDLERS.get(driver_type)
    if handler:
        dt_spec_line, prop_name_from_handler = handler(node_macro_prefix, node, label_str)
        if dt_spec_line: # dt_spec_line could be None if handler decides not to generate anything
            builder.add_line(dt_spec_line)
        if prop_name_from_handler: # prop_name_from_handler could be None
            dt_spec_prop_name_used = prop_name_from_handler
    elif driver_type != "unknown": # Avoid message for generic unknown nodes unless classified
        builder.add_comment(f"INFO: No specific dt_spec/device_ptr handler for driver type '{driver_type}' in {label_str}")

    # Add an empty line only if there was a dt_spec line or a comment about it
    if handler or (driver_type != "unknown"):
        builder.add_empty_line() 
        
    builder.add_comment("Standard properties from devicetree node as constexpr")
    
    processed_props_for_constexpr = False
    for prop_name, prop_obj in node.props.items():
        # Skip property if it was already used by the dt_spec_handler (e.g. "gpios" for GPIO_DT_SPEC_GET)
        if prop_name == dt_spec_prop_name_used and prop_obj.type == "phandle-array":
            continue
        
        if prop_name == "label": # This is the 'label = "foo";' DTS property
            value_str = cpp_value_repr(prop_obj)
            # "label" is a common DTS property name, prefix it to be safe and consistent
            cpp_safe_label_prop_name = format_property_name_for_cpp("prop_label")
            builder.add_constexpr_auto_member(cpp_safe_label_prop_name, value_str)
            processed_props_for_constexpr = True
            continue

        # Skip properties that are complex and typically part of the _DT_SPEC macros
        # or not easily representable as simple constexpr.
        if prop_obj.type in ["phandle-array", "phandle", "phandles", "path", "compound"]:
            # Allow 'reg' and 'interrupts' to be processed if cpp_value_repr can handle them (e.g. as std::array)
            if prop_name not in ["reg", "interrupts"]:
                # builder.add_comment(f"Property '{prop_name}' of type '{prop_obj.type}' skipped for constexpr.")
                continue

        value_str = cpp_value_repr(prop_obj)
        if value_str is not None:
            prop_cpp_name = format_property_name_for_cpp(prop_name)
            builder.add_constexpr_auto_member(prop_cpp_name, value_str)
            processed_props_for_constexpr = True
        # else:
        #     builder.add_comment(f"Property '{prop_name}' of type '{prop_obj.type}' not converted to constexpr by cpp_value_repr.")
    
    if not processed_props_for_constexpr and not (handler or (driver_type != "unknown")):
        # If no dt_spec and no constexpr properties were added, the "Standard properties..." comment might be lonely.
        # Remove the comment if it's the last thing added and nothing followed.
        if builder._lines and builder._lines[-1].strip().endswith("Standard properties from devicetree node as constexpr"):
            builder._lines.pop() # Remove the comment
        # Also remove the preceding empty line if it exists and was for this comment
        if builder._lines and builder._lines[-1].strip() == "":
             builder._lines.pop()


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

                struct_name = str2ident(label)
                
                # Comment for the struct itself, written directly to file before builder.render()
                header_file.write(f"// Devicetree node: {node.path} (label: {label})\n")
                
                builder = CppStructBuilder(struct_name)

                driver_type = classify_driver(node)
                if driver_type is None: 
                    driver_type = "unknown"

                generate_dt_spec_and_props(builder, node, label, driver_type)
                
                header_file.write(builder.render() + "\n\n")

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
