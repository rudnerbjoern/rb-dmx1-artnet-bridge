"use strict";

const fields = ["net", "subnet", "universe"].map(id => document.getElementById(id));
const command = document.getElementById("command");

function updateAddress() {
  if (fields.some(field => !field.validity.valid)) {
    command.value = "Enter whole numbers within the indicated ranges.";
    return;
  }
  const [net, subnet, universe] = fields.map(field => field.valueAsNumber);
  const address = (net << 8) | (subnet << 4) | universe;
  command.value = `rb-dmx1-artnet-bridge --universe ${address}`;
}

for (const field of fields) field.addEventListener("input", updateAddress);
updateAddress();
