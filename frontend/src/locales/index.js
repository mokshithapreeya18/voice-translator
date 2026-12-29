import { addLanguages } from "../strings.js";
import { unpack } from "./keys.js";
import india from "./india.js";
import europe from "./europe.js";

addLanguages({ ...unpack(india), ...unpack(europe) });
