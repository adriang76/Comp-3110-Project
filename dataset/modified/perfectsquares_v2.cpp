class Solution {
public:
    int numSquares(int n) {
        vector<int> dp(n+1, 0);
        for(int i = 1; i < n;i++){
            int j = 1;
            int m = 999999;
            while((j*j) <= i){
                if(i - (pow(j,2)) >= 0){
                    int c = dp[i - (j*j)] + 1;
                    if(c < m){
                    m = c;
                    }
                }
                j++;
            }
            dp[i] = m;
        }
        return dp[n];
    }
};
