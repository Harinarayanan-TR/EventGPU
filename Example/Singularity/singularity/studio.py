"""EventRay 4 live Doran observer. One persistent GL worker and coalesced requests."""
import os,sys,threading,subprocess
from core import *
os.environ.pop('QT_QPA_PLATFORM_PLUGIN_PATH',None)
os.environ.pop('QT_QPA_FONTDIR',None)
from PyQt5.QtCore import Qt,QThread,pyqtSignal,QTimer,QUrl
from PyQt5.QtGui import QImage,QPixmap,QPainter,QColor,QPen,QDesktopServices
from PyQt5.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,QSlider,QComboBox,QFrame,QSizePolicy
class Renderer(QThread):
    done=pyqtSignal(object)
    fail=pyqtSignal(str)
    def __init__(self):
        super().__init__()
        self.lock=threading.Condition();self.request=None;self.quit_now=False
    def submit(self,record):
        with self.lock:self.request=record;self.lock.notify()
    def finish(self):
        with self.lock:self.quit_now=True;self.lock.notify()
        self.wait()
    def run(self):
        try:
            j=Scene();d=Bridge(shape=selected())
            cache=None
            while True:
                with self.lock:
                    self.lock.wait_for(lambda:self.quit_now or self.request is not None)
                    if self.quit_now:break
                    job=self.request;self.request=None
                i,t,mode,x,y,small,ev=job
                start=time.monotonic()
                if mode==2:
                    t=43.
                    path=OUT/'plates/approach-linear.f16'
                    if not path.exists():self.fail.emit('Run plates.py chapters for linear inspection');continue
                    if cache is None:
                        src=np.memmap(path,dtype='<f2',mode='r',shape=(2160,4096,3))
                        cache=cv2.resize(src.astype('f'),(1216,642),interpolation=cv2.INTER_AREA)
                    a=cache.copy()
                else:
                    w,h=(342,180) if small else (912,480)
                    a=d.image(j.params(t,w,h,'draft' if small else 'fine',science=mode==1))
                if mode==2:
                    a*=2.**(ev/10.)
                    a=np.sqrt(a/(1.+a))
                    f=cv2.cvtColor((a*255+.5).astype('B'),cv2.COLOR_RGB2BGR)
                else:f=grade(a,j,t,mode==1)
                p=j.params(t,608,320,'reference',science=True);p[22]=0
                q=d.probe(p,x,y)
                self.done.emit((job,f,q,time.monotonic()-start,d.guard.temp()))
        except Exception as e:self.fail.emit(str(e))
class Screen(QWidget):
    clicked=pyqtSignal(float,float)
    def __init__(self):
        super().__init__();self.image=None;self.rect0=None
        self.setMinimumSize(450,244)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.setCursor(Qt.CrossCursor)
    def paintEvent(self,event):
        qp=QPainter(self);qp.fillRect(self.rect(),QColor('#030508'))
        if self.image is None:return
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        size=self.image.size().scaled(self.size(),Qt.KeepAspectRatio)
        r=self.rect();r.setSize(size);r.moveCenter(self.rect().center());self.rect0=r
        qp.drawImage(r,self.image)
        x=int(r.x()+r.width()*self.sx);y=int(r.y()+r.height()*self.sy)
        qp.setPen(QPen(QColor('#000000'),3));qp.drawEllipse(x-7,y-7,14,14)
        qp.setPen(QPen(QColor('#92f2df'),1));qp.drawEllipse(x-7,y-7,14,14)
    def mousePressEvent(self,e):
        r=self.rect0
        if r and r.contains(e.pos()):self.clicked.emit((e.x()-r.x())/r.width(),(e.y()-r.y())/r.height())
class Lab(QWidget):
    def __init__(self):
        super().__init__();self.j=Scene();self.x=306;self.y=200;self.seq=0
        self.setWindowTitle('EventRay 4   /   Relativity')
        self.resize(1240,726)
        self.setStyleSheet('''
        QWidget{background:#0d1117;color:#e6e8ed;font:14px Lato;}
        QPushButton,QComboBox{background:#1d2632;border:1px solid #313b45;border-radius:5px;padding:8px 10px}
        QPushButton:hover{border-color:#e3b38e}QLabel#label{color:#92d9ce;font: bold 12px Lato}
        QLabel#values{font:13px "DejaVu Sans Mono";color:#e6e8ed}
        QSlider::groove:horizontal{background:#37404e;height:4px}
        QSlider::sub-page:horizontal{background:#e5b187}
        QSlider::handle:horizontal{background:#fff1dd;width:13px;margin:-5px 0;border-radius:6px}
        ''')
        v=QVBoxLayout(self);v.setContentsMargins(22,16,22,20);v.setSpacing(14)
        bar=QHBoxLayout();v.addLayout(bar)
        title=QLabel('EVENTRAY   /   4.0     •     RELATIVITY');title.setStyleSheet('font:bold 16px Lato;color:#efd3b6')
        bar.addWidget(title);bar.addStretch()
        self.mode=QComboBox();self.mode.addItems(['Gargantua   /   Cinema','Physical shift   /   Fixed exposure','Linear plate   /   00:43'])
        bar.addWidget(self.mode)
        def button(row,name,call):
            b=QPushButton(name);b.clicked.connect(call);row.addWidget(b);return b
        button(bar,'EventExperience  ↗',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(ROOT/'EventExperience.html'))))
        row=QHBoxLayout();row.setSpacing(19);v.addLayout(row,1)
        self.screen=Screen();row.addWidget(self.screen,1);self.screen.clicked.connect(self.pick)
        pane=QVBoxLayout();pane.setSpacing(9);row.addLayout(pane)
        def label(text='',style='label'):
            l=QLabel(text);l.setObjectName(style);l.setFixedWidth(262);pane.addWidget(l);return l
        label('RAIN OBSERVER     /     a = +0.720')
        self.observer=label('Loading trajectory…','values')
        pane.addSpacing(9);label('PHOTON     /     DOUBLE PRECISION')
        self.ray=label('Select a point on the image','values')
        self.export=button(pane,'Save ray and Stokes test',self.save)
        pane.addStretch()
        self.ev=QSlider(Qt.Horizontal);self.ev.setRange(-50,50)
        self.evlabel=label('PLATE EXPOSURE');pane.addWidget(self.ev)
        self.status=label('Starting compute kernel…');self.status.setWordWrap(True)
        controls=QHBoxLayout();v.addLayout(controls)
        self.stamp=QLabel();self.stamp.setFixedWidth(110);controls.addWidget(self.stamp)
        self.slider=QSlider(Qt.Horizontal);self.slider.setRange(0,7199);self.slider.setValue(1290);controls.addWidget(self.slider,1)
        button(controls,'Horizon  02:45',lambda:self.goto(4957))
        chapters=QHBoxLayout();v.addLayout(chapters)
        for k,(t,name)in enumerate(self.j.cfg['chapters']):
            button(chapters,f'{k+1}   {name}',lambda _,sec=t:self.goto(sec*30))
        self.worker=Renderer();self.worker.done.connect(self.receive);self.worker.fail.connect(self.status.setText);self.worker.start()
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.ask)
        self.slider.valueChanged.connect(self.slide);self.slider.sliderReleased.connect(self.ask)
        self.mode.currentIndexChanged.connect(self.change);self.ev.valueChanged.connect(self.ask)
        self.change()
    def goto(self,i):
        if self.mode.currentIndex()==2:self.mode.setCurrentIndex(0)
        self.slider.setValue(i);self.ask()
    def slide(self):
        self.ask(small=True);self.timer.start(230)
    def change(self):
        plate=self.mode.currentIndex()==2
        self.slider.setEnabled(not plate)
        if plate:self.slider.setValue(1290)
        self.ev.setVisible(plate);self.evlabel.setVisible(plate);self.ask()
    def pick(self,x,y):
        self.x=min(607,int(x*608));self.y=min(319,int(y*320));self.ask()
    def ask(self,*_,small=False):
        t=self.slider.value()/30;self.seq+=1
        self.evlabel.setText('LINEAR PLATE     /     %+.1f EV'%(self.ev.value()/10))
        self.stamp.setText('%02d:%02d  ·  %02d'%(t//60,t%60,self.slider.value()%30))
        self.worker.submit((self.seq,t,self.mode.currentIndex(),self.x,self.y,small,self.ev.value()))
    def receive(self,result):
        (i,t,mode,x,y,small,ev),f,d,dt,temp=result
        if i!=self.seq:return
        self.screen.image=QImage(f.data,f.shape[1],f.shape[0],f.strides[0],QImage.Format_BGR888).copy()
        self.screen.sx=(x+.5)/608;self.screen.sy=(y+.5)/320;self.screen.update()
        r,T,yaw,pitch,roll,fov,e=self.j.state(t)
        self.observer.setText(f"Radius     {r:9.5f} M\nProper     {T*self.j.unit/3600:9.5f} h\nYaw        {yaw:9.3f}°\nField      {fov:9.3f}°\n"+('Inside outer horizon' if r<self.j.rplus else 'Outside outer horizon'))
        sky={1:'Sky',0:'Limit',-1:'No sky'}[d[4]]
        hit=f"First r    {d[11]:9.4f} M\nDelay      {d[12]:9.4f} M\nShift g    {d[13]:9.4f}" if d[11] else 'No disk intersection'
        self.ray.setText(f"{x:3} × {y:3}   /   {sky}\nE          {d[0]:9.5f}\nL          {d[1]:9.5f}\nQ          {d[2]:9.5f}\nRK steps   {d[5]:9.0f}\nResidual    {d[6]:.2e}\n"+hit)
        self.status.setText(f'{f.shape[1]} × {f.shape[0]}    /    {dt*1000:.0f} ms    /    {temp} °C')
        if '--test' in sys.argv and not small:QTimer.singleShot(120,self.test)
    def test(self):
        if self.seq==1:self.pick(.48,.61);return
        self.grab().save(str(EVID/'workbench.png'));print(self.observer.text(),self.ray.text());self.close()
    def save(self):
        from PyQt5.QtCore import QProcess
        self.export.setEnabled(False);self.status.setText('Computing path…')
        self.task=QProcess(self);self.task.setWorkingDirectory(str(ROOT))
        self.task.finished.connect(self.saved)
        self.task.start(sys.executable,['singularity/lab.py',str(self.slider.value()/30),str(self.x),str(self.y)])
    def saved(self,code,*_):
        self.export.setEnabled(True);self.status.setText('Saved in renders/singularity/lab' if not code else 'Export failed. See console.')
        print(bytes(self.task.readAllStandardError()).decode())
    def closeEvent(self,e):
        self.timer.stop();self.worker.finish();e.accept()
if __name__=='__main__':
    app=QApplication(sys.argv);w=Lab();w.show()
    if '--test' in sys.argv:QTimer.singleShot(30000,lambda:app.exit(2))
    code=app.exec_();w.worker.finish();sys.exit(code)
