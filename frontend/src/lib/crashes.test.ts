import { afterEach, describe, expect, it } from "vitest";

import { ApiError } from "../api/client";
import { chooseCrashReports, describeCrash, isLostConnection, readCrashChoice } from "./crashes";

const HERE = window.location.origin;

function broken(stack: string, name = "TypeError"): Error {
  const error = new Error("no payee called Rao, 4512");
  error.name = name;
  error.stack = stack;
  return error;
}

afterEach(() => {
  localStorage.clear();
});

describe("what is told of a crash", () => {
  it("takes the places from Chrome's words, and never the message, even one of several lines", () => {
    const report = describeCrash(
      broken(
        `TypeError: no payee called Rao\n4512\n    at Row (${HERE}/assets/index-B1x.js:1:234)\n    at ${HERE}/assets/index-B1x.js:1:99\n    at async load (${HERE}/assets/index-B1x.js?v=2:3:4)`,
      ),
    );
    expect(report).toMatchObject({
      app: "web",
      error: "TypeError",
      places: ["Row@/assets/index-B1x.js:1:234", "-@/assets/index-B1x.js:1:99", "load@/assets/index-B1x.js:3:4"],
    });
    expect(JSON.stringify(report)).not.toMatch(/Rao|4512/);
  });

  it("takes them from Safari's and Firefox's words", () => {
    const report = describeCrash(broken(`Row@${HERE}/assets/index-B1x.js:1:234\n@${HERE}/assets/index-B1x.js:1:99`));
    expect(report?.places).toEqual(["Row@/assets/index-B1x.js:1:234", "-@/assets/index-B1x.js:1:99"]);
  });

  it("only finode's own files count, and never a page's address", () => {
    expect(describeCrash(broken("Error: x\n    at run (chrome-extension://abc/content.js:1:2)"))).toBeNull();
    expect(describeCrash(broken(`Error: x\n    at run (${HERE}/tags/goa-trip:1:2)`))).toBeNull();
  });

  it("an answer of the server and a lost connection are not crashes", () => {
    expect(describeCrash(new ApiError(409, "Rao is in use"))).toBeNull();
    expect(describeCrash("thrown text")).toBeNull();
    expect(isLostConnection(new TypeError("Failed to fetch"))).toBe(true);
    expect(isLostConnection(new TypeError("x is undefined"))).toBe(false);
  });

  it("an error's name is kept to what a name looks like", () => {
    const report = describeCrash(broken(`x@${HERE}/assets/a.js:1:2`, "Paid Rao"));
    expect(report?.error).toBe("Paid_Rao");
  });
});

describe("the choice", () => {
  it("is not made until the person makes it", () => {
    expect(readCrashChoice()).toBeNull();
    chooseCrashReports(true);
    expect(readCrashChoice()).toBe("on");
    chooseCrashReports(false);
    expect(readCrashChoice()).toBe("off");
  });
});
