#pragma once

namespace ZPP
{

struct GPIO {
	enum class Output {
		ACTIVE,
		INACTIVE
	};

	virtual ~GPIO() = default;
	virtual bool configure(Output cfg) = 0;
	virtual bool toggle() = 0;
};

} // namespace ZPP
