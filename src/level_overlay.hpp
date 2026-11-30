#pragma once
#include <array>
using RGB=std::array<int,3>;
RGB rgb(const B&p,int i){return {p[3*i],p[3*i+1],p[3*i+2]};}
int distance2(RGB a,RGB b){int s=0;for(int k=0;k<3;k++){int d=a[k]-b[k];s+=d*d;}return s;}
B overlay(const B&p,int color,int weight){B out(256);auto target=rgb(p,color);weight=std::min(weight,255)>>1;for(int i=1;i<256;i++){auto c=rgb(p,i);for(int k=0;k<3;k++){int d=(c[k]-target[k])*weight; c[k]-=d>=0?d/128:-((-d+127)/128);}int best=32767,index=color;for(int j=1;j<=127;j++){if(j==i)continue;int d=distance2(c,rgb(p,j));if(d<=best){best=d;index=j;}if(!d)break;}out[i]=index;}return out;}
