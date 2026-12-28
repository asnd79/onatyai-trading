from trading_commander.scanner import next_scan_symbol


def test_next_scan_symbol_rotates_one_pair_at_a_time():
    symbols = ["po.EURUSD_otc", "po.GBPUSD_otc", "po.AUDCAD_otc"]
    first, cursor = next_scan_symbol(symbols, 0)
    second, cursor = next_scan_symbol(symbols, cursor)
    third, cursor = next_scan_symbol(symbols, cursor)
    fourth, cursor = next_scan_symbol(symbols, cursor)
    assert [first, second, third, fourth] == [symbols[0], symbols[1], symbols[2], symbols[0]]
    assert cursor == 1


def test_next_scan_symbol_deduplicates_and_handles_cursor_wrap():
    symbol, cursor = next_scan_symbol(["po.EURUSD_otc", "po.EURUSD_otc", "po.GBPUSD_otc"], 3)
    assert symbol == "po.GBPUSD_otc"
    assert cursor == 0
