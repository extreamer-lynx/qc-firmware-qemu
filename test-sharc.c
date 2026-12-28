#include <assert.h>
#include <stdint.h>
#include <stdio.h>
enum { max_slots=30 };
#include "sharc-state.h"

int main(void)
{
    virtual_models=1;
    const uint8_t start[]={0x1c,1,0,2, 0,0,0,0, 40,0,0,0, 2,0,0,0,
        0xb0,0x36,0,0, 0,0,0,0, 255,255,255,255,
        0xe0,0x2e,0,0, 1,0,0,0, 255,255,255,255};
    uint8_t bulk[]={0x1d,1,0,2, 0,0,0,0, 28,0,0,0, 1,0,0,0,
        1,0,0,0, 5,0,0,0, 0,0,128,63};
    uint8_t change[]={2,1,0,2, 1,0,0,0, 20,0,0,0, 20,0,0,0, 0,0,0,64};
    sharc_accept(1,start,sizeof start);
    assert(sharc[1][0].model==14000 && sharc[1][1].model==12000);
    sharc_accept(1,bulk,sizeof bulk);
    assert(sharc[1][1].bits[5]==0x3f800000 && sharc[1][1].format[5]==2);
    sharc_accept(1,change,sizeof change);
    assert(sharc[1][0].bits[1]==0x40000000);
    change[0]=3;
    sharc_accept(1,change,sizeof change);
    assert(sharc[1][0].format[1]==3 && !sharc[1][1].format[1]);
    sharc_accept(1,start,sizeof start-1);
    assert(sharc[1][0].format[1]==3);
    sharc_accept(1,start,sizeof start);
    bulk[12]=2;
    sharc_accept(1,bulk,sizeof bulk);
    assert(!sharc[1][1].format[5] && !sharc[1][0].format[1]);
    return 0;
}
