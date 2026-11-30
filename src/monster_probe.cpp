#define LOL_SHAPES_LIBRARY
#include "shapes.cpp"
int main(int argc,char**argv){try{if(argc!=4)throw std::runtime_error("Usage: lol-monster-probe SHP PAL OUTPUT");auto pal=read(argv[2]);if(pal.size()!=768||*std::max_element(pal.begin(),pal.end())>63)throw std::runtime_error("invalid palette");shapes(argv[1],pal,argv[3],true,true);return 0;}catch(const std::exception&e){std::cerr<<e.what()<<'\n';return 1;}}
