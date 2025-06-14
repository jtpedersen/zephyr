#include "zephyr/drivers/gpio.h"
#include <stdio.h>
#include <zephyr/kernel.h>

// #include <zephyr/zpp/drivers/gpio.h>

namespace ZPP
{

// The interface ~/ zephyrs peripheral hardware, but pure virual intereface also for testing
class GPIO
{
      public:
	enum class Output {
		ACTIVE,
		INACTIVE
	};

	virtual ~GPIO() = default;
	virtual bool configure(Output cfg) = 0;
	virtual bool toggle() = 0;
};

} // namespace ZPP

/// Generated
namespace Board
{

namespace DT
{

#define LED0_NODE DT_ALIAS(led0)

struct led_0 {
	inline static const gpio_dt_spec dt_spec = GPIO_DT_SPEC_GET(LED0_NODE, gpios);
};

template<typename From, typename To>
concept ConvertibleTo = requires(From f) {
    static_cast<To>(f);
};

  
template <typename T, typename DTSpecType>
concept isDTSpecType = requires {
	{ T::dt_spec } -> ConvertibleTo<const DTSpecType &>;
};

static_assert(isDTSpecType<led_0, gpio_dt_spec>, "valid led_0");

} // namespace DT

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

template <typename T>
	requires Board::DT::isDTSpecType<T, gpio_dt_spec>
class GPIO: public ZPP::GPIO
{
  public:
	static ZPP::GPIO *acquire() // std::unique_ptr< ? why picolib, why not?
	{

		if (!gpio_is_ready_dt(&T::dt_spec)) {
			return nullptr;
		}
		static bool aquired = false;
		if (!aquired) {
			static auto instance = GPIO<T>();
			aquired = true;
			return &instance; // std::unique_ptr<GPIO>(&instance);
		}
		return nullptr;
	}
	bool configure(ZPP::GPIO::Output cfg) final
	{
		return gpio_pin_configure_dt(&T::dt_spec, to_zephyr_flag(cfg)) >= 0;
	}

	bool toggle() final
	{
		return gpio_pin_toggle_dt(&T::dt_spec) >= 0;
	}
};

} // namespace Board

int main(void)
{
	bool led_state = true;
	auto led = Board::GPIO<Board::DT::led_0>::acquire();
	if (!led) {
		return 0;
	}
	if (!led->configure(ZPP::GPIO::Output::ACTIVE)) {
		return 0;
	}

	while (1) {
		if (!led->toggle()) {
			return 0;
		}

		led_state = !led_state;
		printf("LED state: %s\n", led_state ? "ON" : "OFF");

		k_sleep(K_MSEC(1000));
	}
	return 0;
}
