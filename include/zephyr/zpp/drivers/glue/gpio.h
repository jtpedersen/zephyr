#pragma once
#include <zephyr/zpp/drivers/gpio.h>

namespace ZPP::glue
{

  // TODO: Move all implementation to cpp file to hide / not leak any C api to enable includingthe zpp/devicetree without any thing "kernel"
static gpio_flags_t to_zephyr_flag(ZPP::GPIO::Output cfg)
{
	switch (cfg) {
	case ZPP::GPIO::Output::ACTIVE:
		return GPIO_OUTPUT_ACTIVE;
	case ZPP::GPIO::Output::INACTIVE:
		return GPIO_OUTPUT_INACTIVE;
	}
	return 0;
}

class GPIO: public ZPP::GPIO
{

      public:
	static bool valid(const struct gpio_dt_spec *dt_spec)
	{
		return gpio_is_ready_dt(dt_spec);
	}
	GPIO(const struct gpio_dt_spec *dt_spec) : dt_spec(dt_spec)
	{
	}
	bool configure(ZPP::GPIO::Output cfg) final
	{
		return gpio_pin_configure_dt(dt_spec, to_zephyr_flag(cfg)) >= 0;
	}

	bool toggle() final
	{
		return gpio_pin_toggle_dt(dt_spec) >= 0;
	}

      private:
	const struct gpio_dt_spec *dt_spec;
};
} // namespace ZPP::glue
