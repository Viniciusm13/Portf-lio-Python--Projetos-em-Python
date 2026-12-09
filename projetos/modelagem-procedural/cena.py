import argparse
import math
import sys
from pathlib import Path
import bpy

parser = argparse.ArgumentParser()
parser.add_argument("--saida", type=Path, required=True)
args = parser.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
if args.saida.exists():
    parser.error("A saída já existe.")
S = 1.0
def xy(p):
    return (p[0] * S, p[1] * S)

COL = {}
for chave in ["floor", "furn", "wall"]:
    colecao = bpy.data.collections.new(chave)
    bpy.context.scene.collection.children.link(colecao)
    COL[chave] = colecao

MAT = {}
for nome, cor in [("floor", (.32,.37,.39,1)), ("wall", (.7,.74,.65,1)), ("madeira", (.56,.35,.18,1))]:
    material = bpy.data.materials.new(nome)
    material.diffuse_color = cor
    MAT[nome] = material
def mesh_obj(name,verts,faces,mat,col):
    me=bpy.data.meshes.new('Demo_'+name+'_mesh');me.from_pydata(verts,[],faces);me.update()
    ob=bpy.data.objects.new('Demo_'+name,me);COL[col].objects.link(ob)
    if mat:me.materials.append(MAT[mat] if isinstance(mat,str) else mat)
    return ob


def box(name,loc,size,mat='wall',col='furn',bevel=0):
    x,y,z=[v/2 for v in size]
    vs=[(-x,-y,-z),(x,-y,-z),(x,y,-z),(-x,y,-z),(-x,-y,z),(x,-y,z),(x,y,z),(-x,y,z)]
    fs=[(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    ob=mesh_obj(name,vs,fs,mat,col);ob.location=loc
    if bevel:
        mod=ob.modifiers.new('Arestas_suaves','BEVEL');mod.width=bevel;mod.segments=2
    return ob


def poly_slab(name,poly,z,h,mat,col='floor'):
    coords=[xy(p) for p in poly];n=len(coords)
    vs=[(x,y,z) for x,y in coords]+[(x,y,z+h) for x,y in coords]
    fs=[tuple(reversed(range(n))),tuple(range(n,2*n))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    return mesh_obj(name,vs,fs,mat,col)


def cylinder(name,px,py,rx,ry,h,mat,z=None,col='furn',steps=32):
    x,y=xy((px,py));rx*=S;ry*=S
    verts=[]
    for zz in (0,h):
        verts.extend([(math.cos(i*2*math.pi/steps)*rx,math.sin(i*2*math.pi/steps)*ry,zz) for i in range(steps)])
    faces=[tuple(reversed(range(steps))),tuple(range(steps,steps*2))]+[(i,(i+1)%steps,(i+1)%steps+steps,i+steps) for i in range(steps)]
    ob=mesh_obj(name,verts,faces,mat,col);ob.location=(x,y,.07 if z is None else z)
    return ob


def segment(name,a,b,width,h,mat='wall',col='wall',bottom=.07):
    a=xy(a);b=xy(b);length=math.hypot(b[0]-a[0],b[1]-a[1])
    ob=box(name,((a[0]+b[0])/2,(a[1]+b[1])/2,bottom+h/2),(length,width,h),mat,col)
    ob.rotation_euler.z=math.atan2(b[1]-a[1],b[0]-a[0]);return ob
poly_slab("base", [(0,0),(5,0),(5,4),(0,4)], 0,.18, "floor")
box("bancada",(2,1.4,.85),(2,.8,.15),"madeira", bevel=.03)
for x in [1.25,2.75]:
    for y in [1.1,1.7]:
        cylinder("apoio",x,y,.06,.06,.7,"wall",z=.15)
segment("parede",(0,0),(5,0),.12,2.4)
bpy.ops.wm.save_as_mainfile(filepath=str(args.saida.resolve()))
