"""Tk focus visibility for the existing editor and its scrolling panels."""
def inside(widget,parent):
    if parent is None:return False
    while widget is not None:
        if widget is parent:return True
        widget=getattr(widget,'master',None)
    return False

def reveal(canvas,widget):
    """Scroll only as much as needed to reveal a focused control."""
    if not inside(widget,canvas) or not widget.winfo_viewable():return False
    bbox=canvas.bbox("all")
    if not bbox:return False
    x=widget.winfo_rootx()-canvas.winfo_rootx()
    y=widget.winfo_rooty()-canvas.winfo_rooty()
    moved=False
    axes=((x,widget.winfo_width(),canvas.winfo_width(),canvas.canvasx(0),bbox[0],bbox[2],canvas.xview_moveto),
          (y,widget.winfo_height(),canvas.winfo_height(),canvas.canvasy(0),bbox[1],bbox[3],canvas.yview_moveto))
    for at,length,viewport,start,lo,hi,move in axes:
        if viewport<=8 or hi-lo<=viewport or (0<=at and at+length<=viewport):
            continue
        # Inputs wider than viewport are aligned to their start; keep at least
        # the leading edge visible rather than chasing the distant trailing edge.
        offset=at-4 if at<0 or length>=viewport-8 else at+length-viewport+4
        move(max(0,(start+offset-lo)/(hi-lo)))
        moved=True
    return moved
