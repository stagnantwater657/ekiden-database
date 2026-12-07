"""Small dependency-free HTML tree for explicit, per-site roster adapters."""
from html.parser import HTMLParser
class Node:
 def __init__(self,tag='',attrs=(),parent=None):self.tag=tag;self.attrs=dict(attrs);self.parent=parent;self.children=[]
 def text(self):return ''.join(c if isinstance(c,str) else c.text() for c in self.children)
 def find(self,tag=None,**attrs):
  out=[]
  for c in self.children:
   if isinstance(c,Node):
    if (tag is None or c.tag==tag) and all(v in c.attrs.get(k,'').split() if k=='class' else c.attrs.get(k)==v for k,v in attrs.items()):out.append(c)
    out+=c.find(tag,**attrs)
  return out
class Document(HTMLParser):
 def __init__(self,text):super().__init__(convert_charrefs=True);self.root=Node();self.current=self.root;self.feed(text)
 def handle_starttag(self,tag,attrs):
  n=Node(tag,attrs,self.current);self.current.children.append(n)
  if tag not in ['br','img','hr','meta','input','link','source','area','wbr','embed','param']:self.current=n
 def handle_endtag(self,tag):
  n=self.current
  while n.parent:
   if n.tag==tag:self.current=n.parent;return
   n=n.parent
 def handle_data(self,data):self.current.children.append(data)
