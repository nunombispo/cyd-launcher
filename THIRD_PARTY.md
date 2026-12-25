# Third-party code

## Display drivers

`ili9341.py`, `xpt2046.py`, and `xglcd_font.py` are from
[rdagger/micropython-ili9341](https://github.com/rdagger/micropython-ili9341),
MIT License, Copyright (c) 2020.

The MIT text for those files:

```
MIT License

Copyright (c) 2020

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Board helper

`cyd.py` is the board helper in this repo. The unused `urequests` import was
removed so the menu boots on a stock ESP32 firmware that does not ship that
module. Pins are unchanged.

## SD card driver

`sdcard.py` is from [micropython-lib](https://github.com/micropython/micropython-lib),
`micropython/drivers/storage/sdcard`, module version 0.2.1. The module
directory ships no separate license file, so the micropython-lib top-level
license applies: MIT.
