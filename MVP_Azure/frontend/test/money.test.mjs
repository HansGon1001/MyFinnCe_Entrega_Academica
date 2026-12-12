import test from "node:test";
import assert from "node:assert/strict";
import { cents, formatMoney, moneyInput, visualRatio } from "../src/services/money.ts";

test("normaliza la coma colombiana y conserva la escala", () => {
  assert.equal(moneyInput("25000,5"), "25000.50");
  assert.equal(moneyInput("0"), "0.00");
  for (const input of ["1.000", "1e3", " 1", "-1", "00", "10000000000000000"]) {
    assert.throws(() => moneyInput(input));
  }
  assert.throws(() => moneyInput("0", true));
});

test("preserva dígitos más allá del entero seguro de JavaScript", () => {
  assert.equal(cents("9999999999999999.99"), 999999999999999999n);
  assert.equal(formatMoney("9999999999999999.99"), "COP 9.999.999.999.999.999,99");
  assert.equal(formatMoney("-0.01"), "−COP 0,01");
  assert.equal(formatMoney("75000.00"), "COP 75.000");
  assert.equal(visualRatio(cents("25000.00"), cents("100000.00")), 0.25);
});
