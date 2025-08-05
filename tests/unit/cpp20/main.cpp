#include <zephyr/ztest.h>


ZTEST_SUITE(cpp2x_tests, NULL, NULL, NULL, NULL, NULL);

ZTEST(cpp2x_tests, test_basics)
{
	zassert_true(1, "1 was false");
	zassert_false(0, "0 was true");
	zassert_is_null(NULL, "NULL was not NULL");
	zassert_not_null("foo", "\"foo\" was NULL");
	zassert_equal(1, 1, "1 was not equal to 1");
	zassert_equal_ptr(NULL, NULL, "NULL was not equal to NULL");
}
