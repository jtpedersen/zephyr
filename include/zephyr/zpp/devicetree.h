#pragma once

#include <zephyr/zpp/devicetree_generated.h>
#include <zephyr/zpp/drivers/glue/gpio.h>

namespace ZPP
{

template <typename From, typename To>
concept ConvertibleTo = requires(From f) { static_cast<To>(f); };

template <typename T, typename DTSpecType>
concept isDTSpecType = requires {
	{ T::dt_spec } -> ConvertibleTo<const DTSpecType &>;
};

template <typename T>
	requires ZPP::isDTSpecType<T, gpio_dt_spec>
static ZPP::GPIO *acquire() // std::unique_ptr< ? why picolib, why not?
{
	static bool aquired = false;
	if (!aquired && ZPP::glue::GPIO::valid(&T::dt_spec)) {
		static auto instance = ZPP::glue::GPIO(&T::dt_spec);
		aquired = true;
		return &instance; // std::unique_ptr<GPIO>(&instance);
	}
	return nullptr;
}

  
} // namespace ZPP
