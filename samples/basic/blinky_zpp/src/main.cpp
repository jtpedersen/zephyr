#include "zephyr/drivers/gpio.h"
#include <stdio.h>
#include <zephyr/kernel.h>

#include <zephyr/zpp/drivers/gpio.h>
#include <zephyr/zpp/devicetree.h>

// generated
namespace ZPP::DT
{

#define LED0_NODE DT_ALIAS(led0)

struct led0 {
	inline static const gpio_dt_spec dt_spec = GPIO_DT_SPEC_GET(LED0_NODE, gpios);
};



 } // namespace ZPP::DT

static_assert(isDTSpecType<led0, gpio_dt_spec>, "valid led_0");

int main(void)
{
	bool led_state = true;
	auto led = ZPP::acquire<ZPP::DT::led0>();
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
