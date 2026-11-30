#define main pak_main
#include "main.cpp"
#undef main
#include <iomanip>
#include <map>
#include <set>
uint32_t be(const B& b,size_t p,unsigned n){if(p>b.size()||n>b.size()-p)throw std::runtime_error("truncated EMC2");uint32_t v=0;while(n--)v=(v<<8)|b[p++];return v;}
struct Instruction { size_t pc, next; unsigned op; int arg; unsigned raw; };
std::vector<Instruction> decode(const B& d){
 std::vector<Instruction> out;
 for(size_t i=0;i<d.size()/2;){size_t pc=i; unsigned w=be(d,2*i++,2),op=(w>>8)&31; int arg=0;
 if(w&0x8000){op=0;arg=w&0x7fff;}
 else if(w&0x4000){arg=int(w&255);if(arg>=128)arg-=256;}
 else if(w&0x2000){if(i>=d.size()/2)throw std::runtime_error("missing instruction operand");arg=int(be(d,2*i++,2));if(arg>=32768)arg-=65536;}
 if(op>17)throw std::runtime_error("unknown opcode");
 out.push_back({pc,i,op,arg,w});}return out;
}
// Conservative local argument recovery: only contiguous literal pushes,
// with arity inferred from immediate caller stack cleanup.
void calls(const std::vector<Instruction>& ins,const std::map<std::string,B>& chunks){
 std::map<size_t,std::string> strings;
 if(chunks.count("TEXT")){const auto& t=chunks.at("TEXT");if(t.size()>=2){size_t first=be(t,0,2);for(size_t i=0;i+1<first&&i+1<t.size();i+=2){size_t off=be(t,i,2);if(off>=first&&off<t.size()){auto e=std::find(t.begin()+off,t.end(),0);if(e!=t.end())strings[i/2]=std::string(t.begin()+off,e);}}}}
 std::set<size_t> targets;
 for(const auto& x:ins)if(x.op==0||x.op==15)targets.insert(unsigned(x.arg)&0x7fff);
 if(chunks.count("ORDR")){const auto& o=chunks.at("ORDR");for(size_t i=0;i+1<o.size();i+=2)targets.insert(be(o,i,2));}
 for(size_t i=0;i<ins.size();++i){const auto& x=ins[i];if(x.op!=14)continue;
 int n=-1;if(i+1<ins.size()&&ins[i+1].op==12&&!targets.count(ins[i+1].pc))n=ins[i+1].arg;
 std::vector<int> args; if(n>0&&n<=128){for(size_t j=i;j>0&&args.size()<size_t(n);){if(targets.count(ins[j].pc))break;const auto& a=ins[--j];if(a.op!=3&&a.op!=4)break;args.push_back(a.arg);}}
 std::cout<<"call\t"<<x.pc<<'\t'<<(x.arg&255)<<'\t'<<n<<'\t'<<(n>0&&args.size()==size_t(n)?"literal-complete":"partial-or-unknown");
 for(int a:args){std::cout<<'\t'<<a;}std::cout<<'\n';
 // Engine function signatures verified against ScummVM script_lol.cpp.
 if((x.arg&255)==11 && n==3 && args.size()==3){
 auto it=strings.find(args[0]);
 if(it!=strings.end())std::cout<<"monster-shapes\t"<<x.pc<<'\t'<<it->second<<'\t'<<args[1]<<'\t'<<args[2]<<'\n';
 }
 if((x.arg&255)==63 && n==42){
 std::cout<<"monster-property\t"<<x.pc<<'\t'<<args.size();
 for(int a:args)std::cout<<'\t'<<a;
 std::cout<<'\n';
 }
 if((x.arg&255)==14 && n==10 && args.size()==10){
 std::cout<<"item-property\t"<<x.pc;
 for(int a:args)std::cout<<'\t'<<a;
 std::cout<<'\n';
 }
 for(size_t k=0;k<args.size();++k){auto it=strings.find(args[k]);if(it==strings.end())continue;auto ext=fs::path(it->second).extension();if(ext==".SHP"||ext==".PAL"||ext==".CPS")std::cout<<"candidate\t"<<x.pc<<'\t'<<(x.arg&255)<<'\t'<<k<<'\t'<<it->second<<'\n';}
 }
}
void inspect(const fs::path& p){auto b=read(p);if(b.size()<12||std::string(b.begin(),b.begin()+4)!="FORM"||std::string(b.begin()+8,b.begin()+12)!="EMC2")throw std::runtime_error("bad EMC2 header");size_t end=size_t(be(b,4,4));if(end>b.size()||end<12)throw std::runtime_error("bad FORM size");std::map<std::string,B> chunks;for(size_t q=12;q<end;){if(end-q<8)throw std::runtime_error("truncated chunk");std::string tag(b.begin()+q,b.begin()+q+4);size_t n=be(b,q+4,4);if(n>end-q-8)throw std::runtime_error("bad chunk size");if(!chunks.emplace(tag,B(b.begin()+q+8,b.begin()+q+8+n)).second)throw std::runtime_error("duplicate chunk");q+=8+n+(n%2);}
std::cout<<"# "<<p.string()<<'\n';for(auto& [tag,d]:chunks)std::cout<<"chunk\t"<<tag<<'\t'<<d.size()<<'\n';if(chunks.count("TEXT")){auto& t=chunks.at("TEXT");if(!t.empty()){size_t first=be(t,0,2);if(first<2||first%2||first>t.size())throw std::runtime_error("bad TEXT table");for(size_t i=0;i<first;i+=2){size_t s=be(t,i,2);if(s<first||s>=t.size())throw std::runtime_error("bad TEXT offset");auto e=std::find(t.begin()+s,t.end(),0);if(e==t.end())throw std::runtime_error("unterminated TEXT");std::cout<<"text\t"<<i/2<<'\t';for(auto j=t.begin()+s;j!=e;++j){if(*j>=32&&*j<127&&*j!='\\')std::cout<<char(*j);else std::cout<<"\\x"<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(*j)<<std::dec;}std::cout<<'\n';}}}
auto& d=chunks.at("DATA");if(d.size()%2)throw std::runtime_error("odd DATA");if(chunks.count("ORDR")){auto& o=chunks.at("ORDR");if(o.size()%2)throw std::runtime_error("odd ORDR");for(size_t i=0;i<o.size();i+=2)std::cout<<"entry\t"<<i/2<<'\t'<<be(o,i,2)<<'\n';}
auto ins=decode(d); const char* names[]={"jump","set_ret","push_ret_or_pos","push","push","push_var","push_bp_neg","push_bp_pos","pop_ret_or_pos","pop_var","pop_bp_neg","pop_bp_pos","add_sp","sub_sp","call_engine","jump_if_zero","unary","binary"};
for(const auto& x:ins){std::cout<<"ins\t"<<x.pc<<'\t'<<names[x.op]<<'\t'<<(x.op==14?(x.arg&255):x.arg)<<'\t'<<x.next<<'\n';}
calls(ins,chunks);
for(size_t i=0;i<d.size();i+=2){unsigned w=be(d,i,2);std::cout<<"word\t"<<i/2<<'\t'<<std::hex<<std::setw(4)<<std::setfill('0')<<w<<std::dec<<'\n';}}
int main(int argc,char**argv){if(argc!=2){std::cerr<<"Usage: lol-emc FILE_OR_DIRECTORY\n";return 2;}try{fs::path p=argv[1];if(!fs::is_directory(p)){inspect(p);return 0;}std::vector<fs::path> files;for(auto& e:fs::recursive_directory_iterator(p))if(e.is_regular_file()&&(e.path().extension()==".INI"||e.path().extension()==".INF"))files.push_back(e.path());std::sort(files.begin(),files.end());unsigned ok=0,fail=0;for(auto& f:files){auto b=read(f);if(b.size()<12||std::string(b.begin()+8,b.begin()+12)!="EMC2")continue;try{inspect(f);++ok;}catch(const std::exception& e){std::cerr<<f<<": "<<e.what()<<'\n';++fail;}}std::cerr<<ok<<" EMC2 files, "<<fail<<" failures\n";return fail?1:0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
